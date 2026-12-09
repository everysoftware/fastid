from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from fastid.apps.exceptions import InvalidClientCredentialsError
from fastid.apps.repositories import AppClientIDSpecification
from fastid.apps.schemas import ClientSnapshot
from fastid.cache.exceptions import KeyNotFoundError, LockError, LockLostError
from fastid.database.exceptions import NoResultFoundError
from fastid.database.uow import SQLAlchemyUOW
from fastid.settings.utils import runtime_settings

if TYPE_CHECKING:
    from fastid.cache.locks import DistributedLock
    from fastid.cache.storage import CacheStorage

_CLIENT_CACHE_FILLS: dict[tuple[int, str, str], asyncio.Task[ClientSnapshot]] = {}


class OAuthClientResolver:
    """Resolve and authenticate OAuth client applications with Redis caching and coalescing."""

    def __init__(self, uow: SQLAlchemyUOW, cache: CacheStorage) -> None:
        self.uow = uow
        self.cache = cache

    async def validate_client(self, client_id: str) -> ClientSnapshot:
        if self.uow.is_active and self.uow.session.in_transaction():
            return await self._validate_client(client_id)
        cache_key = f"apps:{client_id}"
        # Share overlapping lookups instead of issuing a Redis round-trip for
        # every waiter after expiry. Shield it from individual request cancellation.
        key = (id(self.cache.client), str(getattr(self.cache, "key", "")), cache_key)
        task = _CLIENT_CACHE_FILLS.get(key)
        if task is None or task.done():
            task = asyncio.create_task(self._validate_client(client_id))
            _CLIENT_CACHE_FILLS[key] = task

            def completed(done: asyncio.Task[ClientSnapshot]) -> None:
                if _CLIENT_CACHE_FILLS.get(key) is done:
                    del _CLIENT_CACHE_FILLS[key]
                if not done.cancelled():
                    done.exception()  # Retrieve failures even if all callers disconnected.

            task.add_done_callback(completed)
        return await asyncio.shield(task)

    async def authenticate_client(self, client_id: str, client_secret: str) -> ClientSnapshot:
        app = await self.validate_client(client_id)
        app.verify_secret(client_secret)
        return app

    async def _validate_client(self, client_id: str) -> ClientSnapshot:
        cache_key = f"apps:{client_id}"
        if (snapshot := await self._read_cached_client(client_id, cache_key)) is not None:
            return snapshot
        # Caller-owned transactions may contain uncommitted state; use them
        # directly rather than waiting for a distributed cache-fill lock.
        if self.uow.is_active and self.uow.session.in_transaction():
            return await self._read_client(self.uow, client_id)

        return await self._fill_client_cache(client_id, cache_key)

    async def _read_cached_client(self, client_id: str, cache_key: str) -> ClientSnapshot | None:
        try:
            return ClientSnapshot.model_validate(await self.cache.get(cache_key))
        except KeyNotFoundError:
            return None
        except (RedisConnectionError, RedisTimeoutError) as exc:
            if not self._redis_pool_exhausted(exc):
                raise
            return await self._read_client_fresh(client_id)

    async def _fill_client_cache(self, client_id: str, cache_key: str) -> ClientSnapshot:
        if (snapshot := await self._read_cached_client(client_id, cache_key)) is not None:
            return snapshot
        try:
            async with self.cache.lock(cache_key, blocking=True, blocking_timeout=10, timeout=120) as lock:
                return await self._populate_client_cache_locked(client_id, cache_key, lock)
        except LockError:
            # Another worker may be filling this key. Preserve token
            # issuance if its distributed lock exceeds our bounded wait.
            return await self._read_client_fresh(client_id)
        except (RedisConnectionError, RedisTimeoutError) as exc:
            if not self._redis_pool_exhausted(exc):
                raise
            return await self._read_client_fresh(client_id)

    async def _populate_client_cache_locked(
        self, client_id: str, cache_key: str, lock: DistributedLock
    ) -> ClientSnapshot:
        if (snapshot := await self._read_cached_client(client_id, cache_key)) is not None:
            return snapshot
        snapshot = await self._read_client_fresh(client_id)
        try:
            await self.cache.set(
                cache_key,
                snapshot.model_dump(mode="json"),
                expire=runtime_settings.get_int("auth.app_expires_in_seconds"),
                lock=lock,
            )
        except LockLostError:
            return await self._read_client_fresh(client_id)
        return snapshot

    async def _read_client_fresh(self, client_id: str) -> ClientSnapshot:
        async with SQLAlchemyUOW(self.uow.session_factory) as read_uow:
            return await self._read_client(read_uow, client_id)

    @staticmethod
    def _redis_pool_exhausted(error: RedisConnectionError | RedisTimeoutError) -> bool:
        return isinstance(error, RedisTimeoutError) or str(error) == "No connection available."

    @staticmethod
    async def _read_client(uow: SQLAlchemyUOW, client_id: str) -> ClientSnapshot:
        try:
            app = await uow.apps.find(AppClientIDSpecification(client_id))
        except NoResultFoundError as e:
            raise InvalidClientCredentialsError from e
        return ClientSnapshot.model_validate(app)
