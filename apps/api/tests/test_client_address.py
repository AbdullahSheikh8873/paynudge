"""SEC-13, ADR 0013: the rate limits count the browser's address, not the web container's.

The web server sends the browser's address in ``X-Forwarded-For``. The API believes that header
only from an address in ``TRUSTED_PROXY_IPS``; from anyone else it is ignored, so a caller cannot
dodge the limits by inventing addresses. The addresses below are from the documentation ranges
(RFC 5737), never real ones.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import Engine

from paynudge.api.app import create_app
from paynudge.api.deps import client_ip
from paynudge.config import Settings
from paynudge.db import get_engine
from paynudge.queue import build_redis, get_redis
from support import DEFAULT_PASSWORD

WEB = "10.89.0.10"  # the web container's fixed address in deploy/local/docker-compose.yml
OTHER_CONTAINER = "10.89.0.130"
BROWSER_1 = "203.0.113.1"
BROWSER_2 = "203.0.113.2"
FAKE = "198.51.100.7"


@pytest.fixture
def make_client(settings: Settings, engine: Engine, redis_client: Any) -> Iterator[Any]:
    """A test client that connects from ``source``, with the API trusting ``trusted``."""
    opened: list[TestClient] = []

    def make(source: str, trusted: str = WEB, **limits: int) -> TestClient:
        app = create_app(settings.model_copy(update={"trusted_proxy_ips": trusted, **limits}))
        redis = build_redis(settings)
        app.dependency_overrides[get_engine] = lambda: engine
        app.dependency_overrides[get_redis] = lambda: redis

        @app.get("/_test/client-ip")
        def seen_address(request: Request) -> dict[str, str]:
            return {"ip": client_ip(request)}

        client = TestClient(app, client=(source, 50000))
        client.__enter__()
        opened.append(client)
        return client

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def seen(client: TestClient, forwarded_for: str | None = None) -> str:
    headers = {"X-Forwarded-For": forwarded_for} if forwarded_for is not None else {}
    return client.get("/_test/client-ip", headers=headers).json()["ip"]


def wrong_login(client: TestClient, email: str, browser: str) -> int:
    return client.post(
        "/v1/auth/login",
        json={"email": email, "password": "wrong-password-1"},
        headers={"X-Forwarded-For": browser},
    ).status_code


# --- whose address is used ----------------------------------------------------------------


def test_the_web_containers_header_gives_the_browsers_address(make_client: Any) -> None:
    assert seen(make_client(WEB), BROWSER_1) == BROWSER_1


def test_without_the_header_the_web_containers_own_address_is_used(make_client: Any) -> None:
    assert seen(make_client(WEB)) == WEB


def test_another_sender_cannot_choose_its_address(make_client: Any) -> None:
    client = make_client(OTHER_CONTAINER)
    assert seen(client, FAKE) == OTHER_CONTAINER
    assert seen(client, f"{FAKE}, {BROWSER_1}") == OTHER_CONTAINER


def test_nobody_is_trusted_by_default(make_client: Any) -> None:
    assert seen(make_client(WEB, trusted=""), FAKE) == WEB


def test_only_the_last_hop_is_believed(make_client: Any) -> None:
    """A browser that sends its own header cannot push a fake address past the proxy's."""
    assert seen(make_client(WEB), f"{FAKE}, {BROWSER_1}") == BROWSER_1


def test_a_network_can_be_trusted(make_client: Any) -> None:
    assert seen(make_client(WEB, trusted="10.89.0.0/28"), BROWSER_1) == BROWSER_1


@pytest.mark.parametrize("value", ["web", "10.89.0.300", "10.89.0.10,caddy", "10.89.0.0/33"])
def test_a_proxy_entry_that_is_not_an_address_stops_start_up(
    settings: Settings, value: str
) -> None:
    with pytest.raises(ValidationError, match="not an IP address or network"):
        Settings.model_validate({**settings.model_dump(), "trusted_proxy_ips": value})


def test_proxy_entries_are_split_on_commas(settings: Settings) -> None:
    parsed = Settings.model_validate(
        {**settings.model_dump(), "trusted_proxy_ips": " 10.89.0.10 , 10.89.0.0/24 ,"}
    )
    assert parsed.trusted_proxies == ["10.89.0.10", "10.89.0.0/24"]


# --- the bug this fixes: one browser's failures no longer block everybody -----------------


def test_failed_logins_from_one_browser_do_not_block_another(make_client: Any) -> None:
    client = make_client(WEB, login_failures_per_ip=3)
    first = [wrong_login(client, f"a{i}@example.com", BROWSER_1) for i in range(4)]
    assert first == [401, 401, 401, 429]
    # Before ADR 0013 this was 429 too: every browser shared the web container's address.
    assert wrong_login(client, "b@example.com", BROWSER_2) == 401


def test_the_per_account_limit_counts_per_browser(make_client: Any) -> None:
    client = make_client(WEB)
    assert [wrong_login(client, "c@example.com", BROWSER_1) for _ in range(6)] == [401] * 5 + [429]
    assert wrong_login(client, "c@example.com", BROWSER_2) == 401


def test_registrations_are_counted_per_browser(make_client: Any) -> None:
    client = make_client(WEB, registrations_per_ip=1)

    def register(email: str, browser: str) -> int:
        return client.post(
            "/v1/auth/register",
            json={"email": email, "password": DEFAULT_PASSWORD, "name": "R"},
            headers={"X-Forwarded-For": browser},
        ).status_code

    assert register("r1@example.com", BROWSER_1) == 201
    assert register("r2@example.com", BROWSER_1) == 429
    assert register("r3@example.com", BROWSER_2) == 201


def test_invented_addresses_from_an_untrusted_sender_still_count_together(
    make_client: Any,
) -> None:
    client = make_client(OTHER_CONTAINER, login_failures_per_ip=3)
    statuses = [wrong_login(client, f"d{i}@example.com", f"198.51.100.{i}") for i in range(4)]
    assert statuses == [401, 401, 401, 429]
