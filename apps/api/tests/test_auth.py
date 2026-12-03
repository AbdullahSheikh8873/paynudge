"""US-01, FR-01, SEC-13: registration, login, tokens and rate limiting."""

import io
import logging
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, text

from paynudge.api.app import create_app
from paynudge.api.deps import CurrentUser
from paynudge.auth.passwords import verify_password
from paynudge.auth.tokens import issue_token
from paynudge.config import Settings
from paynudge.db import get_engine
from paynudge.logs import JsonFormatter
from paynudge.queue import build_redis, get_redis
from support import DEFAULT_PASSWORD

Register = Callable[..., dict[str, Any]]
Login = Callable[..., dict[str, Any]]


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    """Add a test-only protected route; the real protected routes arrive in PR 3."""

    @app.get("/_test/whoami")
    def whoami(user: CurrentUser) -> dict[str, str]:
        return {"id": str(user.id)}

    return app


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def stored_hash(engine: Engine, email: str) -> str:
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT password_hash FROM users WHERE email = :email"), {"email": email}
        ).scalar_one()


# --- registration -------------------------------------------------------------------------


def test_register_returns_user_without_password(client: TestClient) -> None:
    response = client.post(
        "/v1/auth/register",
        json={
            "email": "ann@example.com",
            "password": DEFAULT_PASSWORD,
            "name": "  Ann  ",
            "business_name": "Ann Designs",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ann@example.com"
    assert body["name"] == "Ann"
    assert body["business_name"] == "Ann Designs"
    assert uuid.UUID(body["id"])
    assert "password" not in response.text
    assert "hash" not in response.text


def test_password_is_stored_as_argon2id_hash(register_user: Register, engine: Engine) -> None:
    user = register_user("bob@example.com")
    password_hash = stored_hash(engine, "bob@example.com")
    assert password_hash.startswith("$argon2id$")
    assert user["password"] not in password_hash


def test_duplicate_email_is_rejected_case_insensitively(
    client: TestClient, register_user: Register
) -> None:
    register_user("carol@example.com")
    response = client.post(
        "/v1/auth/register",
        json={"email": "Carol@Example.COM", "password": DEFAULT_PASSWORD, "name": "Carol"},
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": DEFAULT_PASSWORD, "name": "X"},
        {"email": "dan@example.com", "password": "short", "name": "X"},
        {"email": "dan@example.com", "password": DEFAULT_PASSWORD, "name": "   "},
        {"email": "dan@example.com", "password": DEFAULT_PASSWORD, "name": "X", "admin": True},
    ],
)
def test_invalid_registration_is_422(client: TestClient, payload: dict[str, Any]) -> None:
    assert client.post("/v1/auth/register", json=payload).status_code == 422


def test_validation_errors_do_not_echo_the_password(client: TestClient) -> None:
    response = client.post(
        "/v1/auth/register",
        json={"email": "eve@example.com", "password": "tooShort9", "name": "Eve"},
    )
    assert response.status_code == 422
    assert "tooShort9" not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "password"]


# --- login and tokens ---------------------------------------------------------------------


def test_login_returns_access_and_refresh_tokens(
    register_user: Register, login_tokens: Login, settings: Settings
) -> None:
    user = register_user()
    tokens = login_tokens(user["email"])
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == 15 * 60
    claims = jwt.decode(
        tokens["access_token"], settings.jwt_secret.get_secret_value(), algorithms=["HS256"]
    )
    assert claims["sub"] == user["id"]
    assert claims["type"] == "access"
    assert claims["exp"] - claims["iat"] == 15 * 60


def test_login_email_is_case_insensitive(register_user: Register, login_tokens: Login) -> None:
    register_user("fay@example.com")
    assert login_tokens("FAY@example.com")["access_token"]


def test_wrong_password_and_unknown_email_get_the_same_401(
    client: TestClient, register_user: Register
) -> None:
    user = register_user()
    wrong_password = client.post(
        "/v1/auth/login", json={"email": user["email"], "password": "wrong-password-1"}
    )
    unknown_email = client.post(
        "/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-password-1"}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json() == {"detail": "Invalid email or password"}


def test_access_token_opens_protected_route(
    client: TestClient, register_user: Register, login_tokens: Login
) -> None:
    user = register_user()
    tokens = login_tokens(user["email"])
    response = client.get("/_test/whoami", headers=bearer(tokens["access_token"]))
    assert response.status_code == 200
    assert response.json() == {"id": user["id"]}


def test_missing_token_is_401_with_bearer_challenge(client: TestClient) -> None:
    response = client.get("/_test/whoami")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_refresh_token_cannot_be_used_as_access_token(
    client: TestClient, register_user: Register, login_tokens: Login
) -> None:
    tokens = login_tokens(register_user()["email"])
    assert client.get("/_test/whoami", headers=bearer(tokens["refresh_token"])).status_code == 401


def test_expired_access_token_is_rejected(
    client: TestClient, register_user: Register, settings: Settings
) -> None:
    user_id = uuid.UUID(register_user()["id"])
    sixteen_minutes_ago = datetime.now(UTC) - timedelta(minutes=16)
    token = issue_token(settings, user_id, "access", now=sixteen_minutes_ago)
    assert client.get("/_test/whoami", headers=bearer(token)).status_code == 401


def test_token_signed_with_another_key_is_rejected(
    client: TestClient, register_user: Register, settings: Settings
) -> None:
    user_id = uuid.UUID(register_user()["id"])
    attacker = settings.model_copy(update={"jwt_secret": SecretStr("a" * 64)})
    token = issue_token(attacker, user_id, "access")
    assert client.get("/_test/whoami", headers=bearer(token)).status_code == 401


def test_unsigned_alg_none_token_is_rejected(client: TestClient, register_user: Register) -> None:
    now = datetime.now(UTC)
    claims = {
        "iss": "paynudge",
        "sub": register_user()["id"],
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(claims, None, algorithm="none")
    assert client.get("/_test/whoami", headers=bearer(token)).status_code == 401


@pytest.mark.parametrize("token", ["garbage", "a.b.c", ""])
def test_malformed_token_is_rejected(client: TestClient, token: str) -> None:
    assert client.get("/_test/whoami", headers=bearer(token)).status_code == 401


def test_token_for_unknown_user_is_rejected(client: TestClient, settings: Settings) -> None:
    token = issue_token(settings, uuid.uuid4(), "access")
    assert client.get("/_test/whoami", headers=bearer(token)).status_code == 401


def test_token_with_non_uuid_subject_is_rejected(client: TestClient, settings: Settings) -> None:
    now = datetime.now(UTC)
    claims = {
        "iss": "paynudge",
        "sub": "42",
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    assert client.get("/_test/whoami", headers=bearer(token)).status_code == 401


# --- refresh ------------------------------------------------------------------------------


def test_refresh_returns_a_working_access_token(
    client: TestClient, register_user: Register, login_tokens: Login
) -> None:
    tokens = login_tokens(register_user()["email"])
    response = client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 200
    assert "refresh_token" not in response.json()  # not renewed: sessions end after 7 days
    new_access = response.json()["access_token"]
    assert client.get("/_test/whoami", headers=bearer(new_access)).status_code == 200


def test_access_token_cannot_be_used_to_refresh(
    client: TestClient, register_user: Register, login_tokens: Login
) -> None:
    tokens = login_tokens(register_user()["email"])
    response = client.post("/v1/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert response.status_code == 401


def test_refresh_for_deleted_user_is_rejected(
    client: TestClient, register_user: Register, login_tokens: Login, engine: Engine
) -> None:
    user = register_user()
    tokens = login_tokens(user["email"])
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": user["id"]})
    response = client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 401


# --- password hash upgrade ----------------------------------------------------------------


def test_login_upgrades_a_weak_hash(
    register_user: Register, login_tokens: Login, engine: Engine
) -> None:
    user = register_user()
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(DEFAULT_PASSWORD)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE users SET password_hash = :h WHERE id = :id"),
            {"h": weak, "id": user["id"]},
        )
    login_tokens(user["email"])
    upgraded = stored_hash(engine, user["email"])
    assert upgraded != weak
    assert verify_password(upgraded, DEFAULT_PASSWORD)


def test_verify_password_rejects_a_corrupt_hash() -> None:
    assert verify_password("not-a-hash", DEFAULT_PASSWORD) is False
    assert verify_password(None, DEFAULT_PASSWORD) is False


# --- rate limiting (SEC-13) ---------------------------------------------------------------


def wrong_login(client: TestClient, email: str) -> int:
    return client.post(
        "/v1/auth/login", json={"email": email, "password": "wrong-password-1"}
    ).status_code


def test_sixth_failed_login_is_429_even_with_the_right_password(
    client: TestClient, register_user: Register
) -> None:
    email = register_user()["email"]
    assert [wrong_login(client, email) for _ in range(5)] == [401] * 5
    blocked = client.post("/v1/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60


def test_successful_login_resets_the_failure_count(
    client: TestClient, register_user: Register, login_tokens: Login
) -> None:
    email = register_user()["email"]
    for _ in range(4):
        wrong_login(client, email)
    login_tokens(email)
    assert [wrong_login(client, email) for _ in range(5)] == [401] * 5
    assert wrong_login(client, email) == 429


def limited_client(app_settings: Settings, engine: Engine, **limits: int) -> TestClient:
    app = create_app(app_settings.model_copy(update=limits))
    redis = build_redis(app_settings)
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_redis] = lambda: redis
    return TestClient(app)


def test_failed_logins_are_also_limited_per_ip_across_emails(
    settings: Settings, engine: Engine, redis_client: Any
) -> None:
    with limited_client(settings, engine, login_failures_per_ip=3) as client:
        statuses = [wrong_login(client, f"u{i}@example.com") for i in range(4)]
    assert statuses == [401, 401, 401, 429]


def test_registration_is_limited_per_ip(
    settings: Settings, engine: Engine, redis_client: Any
) -> None:
    with limited_client(settings, engine, registrations_per_ip=2) as client:
        statuses = [
            client.post(
                "/v1/auth/register",
                json={"email": f"r{i}@example.com", "password": DEFAULT_PASSWORD, "name": "R"},
            ).status_code
            for i in range(3)
        ]
    assert statuses == [201, 201, 429]


def test_login_fails_closed_when_redis_is_down(app: FastAPI, settings: Settings) -> None:
    unreachable = build_redis(settings.model_copy(update={"redis_port": 1}))
    app.dependency_overrides[get_redis] = lambda: unreachable
    with TestClient(app) as client:
        response = client.post(
            "/v1/auth/login", json={"email": "x@example.com", "password": DEFAULT_PASSWORD}
        )
    assert response.status_code == 503


# --- no secrets or personal data in logs (SEC-14) -----------------------------------------


@pytest.fixture
def all_logs() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter("api"))
    root = logging.getLogger()
    root.addHandler(handler)
    yield stream
    root.removeHandler(handler)


def test_auth_flow_never_logs_passwords_tokens_or_emails(
    client: TestClient, register_user: Register, login_tokens: Login, all_logs: io.StringIO
) -> None:
    email = "secretive@example.com"
    register_user(email)
    tokens = login_tokens(email)
    client.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    wrong_login(client, email)
    output = all_logs.getvalue()
    assert "user registered" in output
    assert "login failed" in output
    secrets = [DEFAULT_PASSWORD, "wrong-password-1", email]
    secrets += [tokens["access_token"], tokens["refresh_token"]]
    for value in secrets:
        assert value not in output
