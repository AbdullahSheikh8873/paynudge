"""Redis client for the reminder queue."""

from functools import lru_cache

from redis import Redis

from paynudge.config import Settings, get_settings


def build_redis(settings: Settings) -> Redis:
    password = settings.redis_password.get_secret_value() if settings.redis_password else None
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        password=password,
        socket_connect_timeout=settings.readiness_timeout_seconds,
        socket_timeout=settings.readiness_timeout_seconds,
        decode_responses=True,
    )


@lru_cache
def get_redis() -> Redis:
    return build_redis(get_settings())
