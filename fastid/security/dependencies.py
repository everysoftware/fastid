from typing import Annotated

from fastapi import Depends

from fastid.cache.dependencies import CacheDep
from fastid.security.rate_limit import RateLimiter


async def get_rate_limiter(cache: CacheDep) -> RateLimiter:
    return RateLimiter(cache)


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]
