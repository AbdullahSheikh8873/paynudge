"""Shared fixtures.

Tests run against real PostgreSQL and Redis containers (``make test``), because the reminder
logic depends on ``SELECT ... FOR UPDATE``, which SQLite cannot do. The test database is
dropped and rebuilt from the Alembic migrations at the start of every run.
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Engine, create_engine, text

from paynudge.api.app import create_app
from paynudge.api.deps import get_email_sender
from paynudge.config import Settings, get_settings
from paynudge.db import build_engine, get_engine
from paynudge.models import Base
from paynudge.queue import build_redis, get_redis
from support import DEFAULT_PASSWORD, RecordingSender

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


@pytest.fixture(autouse=True)
def clean_tables(engine: Engine) -> Iterator[None]:
    """Every test starts with empty tables."""
    yield
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    if tables:
        with engine.begin() as connection:
            connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def redis_client(settings: Settings) -> Iterator[Redis]:
    client = build_redis(settings)
    client.flushdb()
    yield client
    client.flushdb()
    client.close()


@pytest.fixture
def mailer() -> RecordingSender:
    """Captures the emails the API sends. Mailpit itself is tested in test_mailer.py."""
    return RecordingSender()


@pytest.fixture
def app(
    settings: Settings, engine: Engine, redis_client: Redis, mailer: RecordingSender
) -> FastAPI:
    app = create_app(settings)
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_redis] = lambda: redis_client
    app.dependency_overrides[get_email_sender] = lambda: mailer
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


@pytest.fixture
def register_user(client: TestClient) -> Callable[..., dict[str, Any]]:
    """Register a user through the API. Returns the response plus the password used."""

    def register(email: str | None = None, password: str = DEFAULT_PASSWORD) -> dict[str, Any]:
        email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
        response = client.post(
            "/v1/auth/register", json={"email": email, "password": password, "name": "Test User"}
        )
        assert response.status_code == 201, response.text
        return {**response.json(), "password": password}

    return register


@pytest.fixture
def auth_headers(
    register_user: Callable[..., dict[str, Any]],
    login_tokens: Callable[[str, str], dict[str, Any]],
) -> Callable[[], dict[str, str]]:
    """Register a fresh user and return their ``Authorization`` header."""

    def make() -> dict[str, str]:
        user = register_user()
        tokens = login_tokens(user["email"], user["password"])
        return {"Authorization": f"Bearer {tokens['access_token']}"}

    return make


@pytest.fixture
def alice(auth_headers: Callable[[], dict[str, str]]) -> dict[str, str]:
    """Authorization header of a first user."""
    return auth_headers()


@pytest.fixture
def bob(auth_headers: Callable[[], dict[str, str]]) -> dict[str, str]:
    """Authorization header of a second, unrelated user."""
    return auth_headers()


@pytest.fixture
def login_tokens(client: TestClient) -> Callable[[str, str], dict[str, Any]]:
    def login(email: str, password: str = DEFAULT_PASSWORD) -> dict[str, Any]:
        response = client.post("/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return response.json()

    return login
