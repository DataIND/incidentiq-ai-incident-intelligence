"""Fixed-window rate limiting in Redis."""

import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.exceptions import RateLimitedError

logger = logging.getLogger(__name__)

# INCR and EXPIRE must be atomic, or a crash between them blocks a client forever.
_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('TTL', KEYS[1])}
"""


class RateLimiter:
    def __init__(self, redis: Redis, *, enabled: bool = True) -> None:
        self._redis = redis
        self._enabled = enabled

    async def check(self, scope: str, identity: str, *, limit: int, window: int = 60) -> None:
        """Count one request; raise ``RateLimitedError`` when over the limit.

        Fails open: a Redis outage must not take incident response down with it.
        """
        if not self._enabled:
            return
        try:
            count, ttl = await self._redis.eval(
                _SCRIPT, 1, f"ratelimit:{scope}:{identity}", str(window)
            )
        except (RedisError, OSError):
            logger.warning("rate_limiter_unavailable", extra={"scope": scope})
            return
        if count > limit:
            raise RateLimitedError(
                "Too many requests, try again later", headers={"Retry-After": str(max(ttl, 1))}
            )
