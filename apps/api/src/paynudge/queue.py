"""Redis client for the reminder queue.

The queue is a plain Redis list (spec Section 2.4 and 3.7): the scheduler appends reminder ids
with ``RPUSH`` and the worker takes them from the other end with ``BLPOP``, so the oldest id is
handled first. A message carries only the reminder id; everything else is read from PostgreSQL
under a row lock, which is why a duplicate or stale message is harmless.
"""

import uuid
from collections.abc import Sequence
from functools import lru_cache

from redis import Redis

from paynudge.config import Settings, get_settings


def build_redis(settings: Settings, *, socket_timeout: float | None = None) -> Redis:
    """``socket_timeout`` must be longer than any blocking call made with the client (BLPOP)."""
    password = settings.redis_password.get_secret_value() if settings.redis_password else None
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        password=password,
        socket_connect_timeout=settings.readiness_timeout_seconds,
        socket_timeout=socket_timeout or settings.readiness_timeout_seconds,
        decode_responses=True,
    )


@lru_cache
def get_redis() -> Redis:
    return build_redis(get_settings())


def push_reminders(redis: Redis, queue: str, reminder_ids: Sequence[uuid.UUID]) -> int:
    """Append reminder ids to the queue. Returns the queue length after the push."""
    if not reminder_ids:
        return 0
    return int(redis.rpush(queue, *(str(reminder_id) for reminder_id in reminder_ids)))


def pop_reminder(redis: Redis, queue: str, timeout_seconds: int) -> str | None:
    """Wait up to ``timeout_seconds`` for the next message. Returns the raw text, or None."""
    item = redis.blpop([queue], timeout=timeout_seconds)
    return None if item is None else item[1]
