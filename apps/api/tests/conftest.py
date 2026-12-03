"""Shared fixtures.

Tests run against real PostgreSQL and Redis containers (``make test``), because the reminder
logic depends on ``SELECT ... FOR UPDATE``, which SQLite cannot do. The test database is
dropped and rebuilt from the Alembic migrations at the start of every run.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Engine, create_engine, text

from paynudge.api.app import create_app
from paynudge.config import Settings, get_settings
from paynudge.db import build_engine, get_engine
from paynudge.queue import build_redis, get_redis

API_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def settings() -> Settings:
    settings = get_settings()
    # Safety: never drop a database that is not clearly a test database.
    if not settings.db_name.endswith("_test"):
        pytest.exit(f"refusing to run: DB_NAME must end in _test, got {settings.db_name!r}")
    return settings.model_copy(update={"metrics_enabled": False})


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    admin = create_engine(
        settings.database_url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{settings.db_name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{settings.db_name}"'))
    admin.dispose()

    alembic_config = Config(str(API_ROOT / "alembic.ini"))
    alembic_config.attributes["configure_logging"] = False
    command.upgrade(alembic_config, "head")

    engine = build_engine(settings)
    yield engine
    engine.dispose()


@pytest.fixture
def redis_client(settings: Settings) -> Iterator[Redis]:
    client = build_redis(settings)
    client.flushdb()
    yield client
    client.flushdb()
    client.close()


@pytest.fixture
def app(settings: Settings, engine: Engine, redis_client: Redis) -> FastAPI:
    app = create_app(settings)
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_redis] = lambda: redis_client
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client
