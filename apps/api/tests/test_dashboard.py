"""US-08: dashboard totals, scoped to the logged-in user (FR-02), one line per currency."""

from datetime import UTC, datetime, time, timedelta
from typing import Any

from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Engine

from paynudge.config import Settings
from paynudge.scheduler import run_once
from paynudge.worker import handle_reminder
from support import TODAY, Headers, RecordingSender, act, new_invoice, sent_invoice

NOW = datetime.combine(TODAY, time(10, 0), tzinfo=UTC)


def due_in(days: int) -> dict[str, Any]:
    due = TODAY + timedelta(days=days)
    return {"issue_date": str(min(TODAY, due) - timedelta(days=1)), "due_date": str(due)}


def test_dashboard_totals(
    client: TestClient,
    alice: Headers,
    bob: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
) -> None:
    sent_invoice(client, alice, **due_in(10))  # 156.30 EUR, sent
    sent_invoice(client, alice, **due_in(-1))  # 156.30 EUR, becomes overdue
    sent_invoice(client, alice, currency="JPY", **due_in(20))  # no conversion: its own line
    paid = sent_invoice(client, alice, **due_in(5))
    act(client, alice, paid, "mark-paid")
    new_invoice(client, alice)  # a draft is not outstanding
    sent_invoice(client, bob, **due_in(-2))  # Bob's invoice never shows up for Alice

    for reminder in run_once(engine, redis_client, settings, NOW).queued:
        handle_reminder(engine, RecordingSender(), settings, reminder, NOW)

    response = client.get("/v1/dashboard", headers=alice)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "outstanding": [
            {"currency": "EUR", "minor_units": 2, "total_cents": 31260, "invoices": 2},
            # 3 x 1210 + 1.5 x 8000 in yen (0 decimal places) is still 15630 minor units.
            {"currency": "JPY", "minor_units": 0, "total_cents": 15630, "invoices": 1},
        ],
        "overdue_count": 1,
        "reminders_sent": 1,
    }


def test_a_new_user_sees_zeros(client: TestClient, alice: Headers) -> None:
    response = client.get("/v1/dashboard", headers=alice)
    assert response.json() == {"outstanding": [], "overdue_count": 0, "reminders_sent": 0}


def test_the_dashboard_needs_a_login(client: TestClient) -> None:
    assert client.get("/v1/dashboard").status_code == 401
