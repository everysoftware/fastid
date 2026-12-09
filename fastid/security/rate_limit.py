import time
from typing import Annotated

from fastapi import Depends, Request
from redis.exceptions import RedisError
from starlette import status

from fastid.api.exceptions import ClientError
from fastid.cache.dependencies import CacheDep
from fastid.cache.storage import CacheStorage, RedisStorage
from fastid.security.crypto import sha256_hex
from fastid.settings.utils import runtime_settings

_INCR_WITH_EXPIRE_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {current, ttl}
"""

_MEMORY_BUCKETS: dict[str, tuple[int, float]] = {}


class RateLimitExceededError(ClientError):
    message = "Too many requests. Please try again later."
    error_code = "rate_limit_exceeded"
    status_code = status.HTTP_429_TOO_MANY_REQUESTS

    def __init__(self, *, retry_after: int) -> None:
        safe_retry = max(1, retry_after)
        super().__init__(headers={"Retry-After": str(safe_retry)})


class RateLimiter:
    """Redis-backed fixed-window rate limiter with in-memory fallback and runtime settings support."""

    def __init__(self, cache: CacheStorage) -> None:
        self.cache = cache

    async def check(
        self,
        scope: str,
        identifier: str,
        *,
        max_requests: int,
        window_seconds: int,
    ) -> None:
        if not runtime_settings.get_bool("security.rate_limit_enabled"):
            return
        if max_requests <= 0 or window_seconds <= 0:
            return
        bucket_key = self._build_key(scope, identifier)
        count, retry_after = await self._increment(bucket_key, window_seconds)
        if count > max_requests:
            raise RateLimitExceededError(retry_after=retry_after)

    async def enforce(
        self,
        request: Request,
        *,
        scope: str,
        limit_setting: str,
        identifier: str | None = None,
        window_setting: str = "security.rate_limit_window_seconds",
    ) -> None:
        if not runtime_settings.get_bool("security.rate_limit_enabled"):
            return
        max_requests = runtime_settings.get_int(limit_setting)
        window_seconds = runtime_settings.get_int(window_setting)
        client_ip = extract_client_ip(request)
        await self.check(f"{scope}:ip", client_ip, max_requests=max_requests, window_seconds=window_seconds)
        if identifier is not None:
            normalized = identifier.strip().lower()
            if normalized:
                await self.check(
                    f"{scope}:id",
                    normalized,
                    max_requests=max_requests,
                    window_seconds=window_seconds,
                )

    @staticmethod
    def clear_memory_buckets() -> None:
        _MEMORY_BUCKETS.clear()

    async def _increment(self, key: str, window_seconds: int) -> tuple[int, int]:
        if isinstance(self.cache, RedisStorage):
            redis_key = f"{self.cache.key}:{key}"
            try:
                result = await self.cache.client.eval(_INCR_WITH_EXPIRE_LUA, 1, redis_key, str(window_seconds))  # type: ignore[misc]
            except RedisError:
                pass
            else:
                count = int(result[0])
                ttl = int(result[1])
                return count, ttl if ttl > 0 else window_seconds
        return self._increment_memory(key, window_seconds)

    @staticmethod
    def _increment_memory(key: str, window_seconds: int) -> tuple[int, int]:
        now = time.monotonic()
        entry = _MEMORY_BUCKETS.get(key)
        if entry is None or now >= entry[1]:
            expires_at = now + window_seconds
            _MEMORY_BUCKETS[key] = (1, expires_at)
            return 1, window_seconds
        count = entry[0] + 1
        _MEMORY_BUCKETS[key] = (count, entry[1])
        return count, max(1, int(entry[1] - now))

    @staticmethod
    def _build_key(scope: str, identifier: str) -> str:
        digest = sha256_hex(identifier)[:24]
        return f"rl:{scope}:{digest}"


def extract_client_ip(request: Request) -> str:
    if runtime_settings.get_bool("core.behind_proxy"):
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first = forwarded.split(",", 1)[0].strip()
            if first:
                return first
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


async def get_rate_limiter(cache: CacheDep) -> RateLimiter:
    return RateLimiter(cache)


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]
