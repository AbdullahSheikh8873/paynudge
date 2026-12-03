"""Readiness checks for the database and the queue (FR-12)."""

import logging

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

log = logging.getLogger(__name__)


def database_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        log.warning(
            "readiness check failed", extra={"check": "database", "error": type(exc).__name__}
        )
        return False
    return True


def queue_ready(client: Redis) -> bool:
    try:
        client.ping()
    except RedisError as exc:
        log.warning("readiness check failed", extra={"check": "queue", "error": type(exc).__name__})
        return False
    return True
