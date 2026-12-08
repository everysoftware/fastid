import os
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

# Disable OpenTelemetry export and use minimal Argon2 cost in tests before importing fastid.
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("FASTID_TRACING_ENABLED", "false")
os.environ.setdefault("FASTID_ARGON2_TIME_COST", "1")
os.environ.setdefault("FASTID_ARGON2_MEMORY_COST", "8")
os.environ.setdefault("FASTID_ARGON2_PARALLELISM", "1")
os.environ.setdefault("FASTID_ADMIN_PASSWORD", "test-admin-password")  # pragma: allowlist secret

import pytest
from alembic.command import upgrade
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, async_sessionmaker

from fastid.admin.factory import AdminAppFactory
from fastid.api.app import api_app
from fastid.cache.config import redis_settings
from fastid.cache.dependencies import get_cache
from fastid.cache.storage import RedisStorage
from fastid.core.app import core_app
from fastid.core.dependencies import log_provider
from fastid.database.dependencies import get_uow_raw
from fastid.database.uow import SQLAlchemyUOW
from fastid.email.dependencies import get_smtp
from fastid.frontend.app import frontend_app
from fastid.integrations.dependencies import get_bot
from tests.config import test_settings
from tests.dependencies import (
    alembic_config,
    get_test_cache,
    get_test_uow,
    test_db_url,
    test_engine,
    test_redis,
    test_session_factory,
)
from tests.utils.db import delete_all, get_temp_db

logger = log_provider.logger(__name__)

CUSTOM_MARKERS = {"slow": "marks tests as slow (deselect with '-m \"not slow\"')"}


def pytest_configure(config: Any) -> None:
    for marker, description in CUSTOM_MARKERS.items():
        config.addinivalue_line("markers", f"{marker}: {description}")


@pytest.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    logger.info("Creating temporary database for testing")
    logger.info("Test database URL: %s", test_db_url)
    async with get_temp_db(test_db_url):
        logger.info("Temporary database created")
        try:
            yield test_engine
        finally:
            await test_engine.dispose()


@pytest.fixture(scope="session")
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return test_session_factory


@pytest.fixture(scope="session", autouse=True)
def db_url(engine: AsyncEngine) -> str:
    logger.info("Applying migrations to temporary database")
    upgrade(alembic_config, "head")
    logger.info("Migrated database to latest version")
    return test_db_url


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    api_app.dependency_overrides[get_uow_raw] = get_test_uow
    api_app.dependency_overrides[get_cache] = get_test_cache
    api_app.dependency_overrides[get_smtp] = lambda: MagicMock()
    api_app.dependency_overrides[get_bot] = lambda: AsyncMock()

    transport = ASGITransport(app=api_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"Content-Type": "application/json"},
    ) as client:
        yield client

    api_app.dependency_overrides = {}


@pytest.fixture
async def frontend_client() -> AsyncIterator[AsyncClient]:
    frontend_app.dependency_overrides[get_uow_raw] = get_test_uow
    frontend_app.dependency_overrides[get_cache] = get_test_cache

    transport = ASGITransport(app=frontend_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"Content-Type": "application/json"},
    ) as client:
        yield client

    frontend_app.dependency_overrides = {}


@pytest.fixture
async def core_client() -> AsyncIterator[AsyncClient]:
    core_app.dependency_overrides[get_uow_raw] = get_test_uow
    core_app.dependency_overrides[get_cache] = get_test_cache
    core_app.dependency_overrides[get_smtp] = lambda: MagicMock()
    core_app.dependency_overrides[get_bot] = lambda: AsyncMock()

    transport = ASGITransport(app=core_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"Content-Type": "application/json"},
    ) as client:
        yield client

    core_app.dependency_overrides = {}


@pytest.fixture
async def conn(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    async with engine.begin() as conn:  # type: AsyncConnection
        yield conn


@pytest.fixture
async def session(
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session

    await delete_all(engine)


@pytest.fixture
def uow_raw(session_factory: async_sessionmaker[AsyncSession]) -> SQLAlchemyUOW:
    return SQLAlchemyUOW(session_factory)


@pytest.fixture
async def uow(uow_raw: SQLAlchemyUOW, engine: AsyncEngine) -> AsyncIterator[SQLAlchemyUOW]:
    async with uow_raw:
        yield uow_raw

    await delete_all(engine)


@pytest.fixture(scope="session")
async def redis_client() -> AsyncIterator[Redis]:
    logger.info("Test redis URL: %s", test_settings.redis_url)
    yield test_redis
    await test_redis.aclose(close_connection_pool=True)


@pytest.fixture
async def cache(redis_client: Redis) -> AsyncIterator[RedisStorage]:
    yield RedisStorage(redis_client, key=redis_settings.major_key)
    await test_redis.flushdb()


@pytest.fixture
async def admin_client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    api_app.dependency_overrides[get_uow_raw] = get_test_uow
    api_app.dependency_overrides[get_cache] = get_test_cache
    frontend_app.dependency_overrides[get_uow_raw] = get_test_uow
    frontend_app.dependency_overrides[get_cache] = get_test_cache

    root = FastAPI()
    test_admin_app = AdminAppFactory(engine, base_url="", title="FastID Admin").create()
    root.mount("/api/v1", api_app)
    root.mount("/admin", test_admin_app)
    root.mount("", frontend_app)

    async with AsyncClient(transport=ASGITransport(app=root), base_url="http://testserver") as client:
        yield client

    api_app.dependency_overrides = {}
    frontend_app.dependency_overrides = {}
