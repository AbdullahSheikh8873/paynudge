"""Fixed-window rate limiting in Redis (SEC-13).

Each limiter counts events per key in a time window with ``INCR`` and ``EXPIRE``. Key parts
(client IP, email) are hashed, so no email address is stored in Redis.
"""

import hashlib

from redis import Redis


class RateLimitedError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"rate limited, retry after {retry_after}s")
        self.retry_after = retry_after


class FixedWindowLimiter:
    def __init__(self, redis: Redis, scope: str, limit: int, window_seconds: int) -> None:
        self.redis = redis
        self.scope = scope
        self.limit = limit
        self.window_seconds = window_seconds

    def _key(self, parts: tuple[str, ...]) -> str:
        digest = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:32]
        return f"paynudge:ratelimit:{self.scope}:{digest}"

    def check(self, *parts: str) -> None:
        """Raise RateLimitedError if the limit is already reached. Does not count an event."""
        key = self._key(parts)
        if int(self.redis.get(key) or 0) >= self.limit:
            raise RateLimitedError(retry_after=max(1, int(self.redis.ttl(key))))

    def hit(self, *parts: str) -> None:
        """Count one event. The window starts at the first event and is never extended."""
        key = self._key(parts)
        pipeline = self.redis.pipeline()
        pipeline.incr(key)
        pipeline.expire(key, self.window_seconds, nx=True)
        pipeline.execute()

    def reset(self, *parts: str) -> None:
        self.redis.delete(self._key(parts))
