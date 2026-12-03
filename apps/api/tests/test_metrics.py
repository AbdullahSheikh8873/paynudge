"""FR-13: Prometheus metrics on the separate internal port."""

import urllib.request
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from paynudge.api.app import create_app
from paynudge.config import Settings
from paynudge.metrics import start_metrics_server


@pytest.fixture
def metrics_url() -> Iterator[str]:
    server, _thread = start_metrics_server(0, addr="127.0.0.1")
    yield f"http://127.0.0.1:{server.server_port}/metrics"
    server.shutdown()
    server.server_close()


def scrape(url: str) -> str:
    with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310  # fixed local URL
        assert response.status == 200
        return response.read().decode()


def test_request_metrics_use_route_template_not_raw_path(
    client: TestClient, metrics_url: str
) -> None:
    client.get("/healthz")
    client.get("/no-such-page/abc123")
    body = scrape(metrics_url)
    assert 'paynudge_http_requests_total{method="GET",route="/healthz",status="200"}' in body
    assert 'route="unmatched",status="404"' in body
    assert "abc123" not in body
    assert "paynudge_http_request_duration_seconds_bucket" in body


def test_app_lifespan_starts_and_stops_metrics_server(settings: Settings) -> None:
    app: FastAPI = create_app(
        settings.model_copy(update={"metrics_enabled": True, "metrics_port": 0})
    )
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
