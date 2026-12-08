from collections.abc import AsyncIterator
from functools import lru_cache
from typing import cast

import httpx
import pytest
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from starlette import status

from fastid.apps.schemas import AppDTO
from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.cache.storage import CacheStorage
from fastid.core.dependencies import log_provider
from fastid.database.uow import SQLAlchemyUOW
from fastid.notify.models import EmailTemplate, TelegramTemplate
from fastid.notify.schemas import UserAction
from fastid.notify.utils import collect_email_templates, collect_telegram_templates
from fastid.oauth import dependencies as oauth_deps
from fastid.oauth.models import OAUTH_PROVIDER_NAMES, OAuthProvider
from fastid.security.crypto import generate_otp
from fastid.webhooks.models import Webhook
from fastid.webhooks.senders import dependencies as webhook_sender_deps
from tests import mocks
from tests.dependencies import get_test_uow
from tests.utils.auth import authorize_password_grant, register_user
from tests.utils.db import delete_all
from tests.utils.webhooks import create_webhook

logger = log_provider.logger(__name__)


def _mock_webhook_handler(request: httpx.Request) -> httpx.Response:
    if request.url.scheme not in {"http", "https"}:
        msg = f"Unsupported protocol: {request.url.scheme!r}"
        raise httpx.UnsupportedProtocol(msg)
    return httpx.Response(status.HTTP_200_OK, json={"ok": True})


@pytest.fixture(scope="session")
async def _mock_webhook_http_client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.MockTransport(_mock_webhook_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        yield http_client


@pytest.fixture(autouse=True)
def _mock_webhook_transport(
    monkeypatch: pytest.MonkeyPatch,
    _mock_webhook_http_client: httpx.AsyncClient,
) -> None:
    monkeypatch.setattr(webhook_sender_deps, "client", _mock_webhook_http_client)


def _mock_avatar_handler(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(status.HTTP_404_NOT_FOUND)


@pytest.fixture(scope="session")
async def _mock_avatar_http_client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.MockTransport(_mock_avatar_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        yield http_client


@pytest.fixture(autouse=True)
def _mock_avatar_transport(
    monkeypatch: pytest.MonkeyPatch,
    _mock_avatar_http_client: httpx.AsyncClient,
) -> None:
    monkeypatch.setattr(oauth_deps, "avatar_http_client", _mock_avatar_http_client)


@lru_cache(maxsize=1)
def _seed_template_specs() -> tuple[list[tuple[str, str, str]], list[tuple[str, str]]]:
    email_specs = [(t.slug, t.subject, t.source) for t in collect_email_templates()]
    telegram_specs = [(t.slug, t.source) for t in collect_telegram_templates()]
    return email_specs, telegram_specs


@pytest.fixture(autouse=True)
async def _reset_db(engine: AsyncEngine) -> AsyncIterator[None]:
    yield
    await delete_all(engine)


@pytest.fixture
async def session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


@pytest.fixture
async def uow(uow_raw: SQLAlchemyUOW) -> AsyncIterator[SQLAlchemyUOW]:
    async with uow_raw:
        yield uow_raw


@pytest.fixture(autouse=True)
async def _reset_redis(redis_client: Redis) -> None:
    await redis_client.flushdb()


@pytest.fixture(autouse=True)
async def _start_app(_reset_db: None) -> None:
    email_specs, telegram_specs = _seed_template_specs()
    async with get_test_uow() as uow:
        uow.session.add_all(
            [
                *(EmailTemplate(slug=slug, subject=subject, source=source) for slug, subject, source in email_specs),
                *(TelegramTemplate(slug=slug, source=source) for slug, source in telegram_specs),
                *(
                    OAuthProvider(name=name, enabled=False, client_id="", client_secret="")
                    for name in OAUTH_PROVIDER_NAMES
                ),
            ]
        )


@pytest.fixture
async def user(client: AsyncClient) -> UserDTO:
    response = await client.post("/register", json=mocks.USER_CREATE.model_dump(mode="json"))
    assert response.status_code == status.HTTP_201_CREATED
    return UserDTO.model_validate_json(response.content)


@pytest.fixture
async def user_su(uow: SQLAlchemyUOW) -> UserDTO:
    return await register_user(uow, mocks.USER_SU_RECORD)


@pytest.fixture
async def user_tg(uow: SQLAlchemyUOW) -> UserDTO:
    return await register_user(uow, mocks.USER_TG_RECORD)


@pytest.fixture
async def user_token(user: UserDTO, client: AsyncClient) -> TokenResponse:
    assert user.email is not None
    return await authorize_password_grant(client, user.email, mocks.USER_CREATE.password)


@pytest.fixture
async def user_su_token(user_su: UserDTO, client: AsyncClient) -> TokenResponse:
    assert user_su.email is not None
    return await authorize_password_grant(client, user_su.email, mocks.USER_SU_CREATE.password)


@pytest.fixture
async def user_tg_token(user_tg: UserDTO, client: AsyncClient) -> TokenResponse:
    assert user_tg.email is not None
    return await authorize_password_grant(client, user_tg.email, mocks.USER_TG_CREATE.password)


async def _create_verify_token(
    client: AsyncClient,
    cache: CacheStorage,
    user: UserDTO,
    user_token: TokenResponse,
    action: UserAction,
) -> str:
    code = generate_otp()
    await cache.set(f"otp:users:{user.id}", code)

    response = await client.post(
        "/otp/verify",
        json={
            "action": action,
            "code": code,
        },
        headers={"Authorization": f"Bearer {user_token.access_token}"},
    )
    assert response.status_code == status.HTTP_200_OK
    content = response.json()
    return cast(str, content["verify_token"])


@pytest.fixture
async def verify_token(client: AsyncClient, cache: CacheStorage, user: UserDTO, user_token: TokenResponse) -> str:
    return await _create_verify_token(client, cache, user, user_token, UserAction.change_password)


@pytest.fixture
async def verify_token_change_email(
    client: AsyncClient, cache: CacheStorage, user: UserDTO, user_token: TokenResponse
) -> str:
    return await _create_verify_token(client, cache, user, user_token, UserAction.change_email)


@pytest.fixture
async def verify_token_delete_account(
    client: AsyncClient, cache: CacheStorage, user: UserDTO, user_token: TokenResponse
) -> str:
    return await _create_verify_token(client, cache, user, user_token, UserAction.delete_account)


@pytest.fixture
async def oauth_app(client: AsyncClient, user_su_token: TokenResponse) -> AppDTO:
    response = await client.post(
        "/apps",
        json=mocks.APP_CREATE.model_dump(mode="json"),
        headers={"Authorization": f"Bearer {user_su_token.access_token}"},
    )
    assert response.status_code == status.HTTP_201_CREATED
    return AppDTO.model_validate_json(response.content)


@pytest.fixture
async def webhook_registration(uow: SQLAlchemyUOW, oauth_app: AppDTO) -> Webhook:
    return await create_webhook(uow, oauth_app, mocks.WEBHOOK_REGISTRATION_RECORD)


@pytest.fixture
async def webhook_login(uow: SQLAlchemyUOW, oauth_app: AppDTO) -> Webhook:
    return await create_webhook(uow, oauth_app, mocks.WEBHOOK_LOGIN_RECORD)


@pytest.fixture
async def webhook_delete(uow: SQLAlchemyUOW, oauth_app: AppDTO) -> Webhook:
    return await create_webhook(uow, oauth_app, mocks.WEBHOOK_DELETE_RECORD)


@pytest.fixture
async def webhook_profile_update(uow: SQLAlchemyUOW, oauth_app: AppDTO) -> Webhook:
    return await create_webhook(uow, oauth_app, mocks.WEBHOOK_UPDATE_PROFILE_RECORD)


@pytest.fixture
async def webhook_change_password(uow: SQLAlchemyUOW, oauth_app: AppDTO) -> Webhook:
    return await create_webhook(uow, oauth_app, mocks.WEBHOOK_CHANGE_PASSWORD)


@pytest.fixture
async def webhook_change_email(uow: SQLAlchemyUOW, oauth_app: AppDTO) -> Webhook:
    return await create_webhook(uow, oauth_app, mocks.WEBHOOK_CHANGE_EMAIL)


@pytest.fixture
async def webhook_wrong_url(uow: SQLAlchemyUOW, oauth_app: AppDTO) -> Webhook:
    return await create_webhook(uow, oauth_app, mocks.WEBHOOK_WRONG_URL)
