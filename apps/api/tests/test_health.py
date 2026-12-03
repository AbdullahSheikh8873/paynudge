"""FR-12: /healthz and /readyz. FR-13: /metrics is not on the public API port."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from paynudge.config import Settings
from paynudge.db import build_engine, get_engine
from paynudge.queue import build_redis, get_redis


def test_healthz_is_ok(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_is_ok_when_database_and_queue_are_up(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "queue": "ok"}}


def test_readyz_is_503_when_database_is_down(app: FastAPI, settings: Settings) -> None:
    unreachable = build_engine(settings.model_copy(update={"db_port": 1}))
    app.dependency_overrides[get_engine] = lambda: unreachable
    with TestClient(app) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "fail", "queue": "ok"}


def test_readyz_is_503_when_queue_is_down(app: FastAPI, settings: Settings) -> None:
    unreachable = build_redis(settings.model_copy(update={"redis_port": 1}))
    app.dependency_overrides[get_redis] = lambda: unreachable
    with TestClient(app) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "queue": "fail"}


def test_readyz_failure_does_not_leak_error_details(app: FastAPI, settings: Settings) -> None:
    unreachable = build_engine(settings.model_copy(update={"db_port": 1}))
    app.dependency_overrides[get_engine] = lambda: unreachable
    with TestClient(app) as client:
        body = client.get("/readyz").text
    assert "connection" not in body.lower()
    assert settings.db_host not in body


def test_metrics_is_not_served_on_the_api_port(client: TestClient) -> None:
    assert client.get("/metrics").status_code == 404
