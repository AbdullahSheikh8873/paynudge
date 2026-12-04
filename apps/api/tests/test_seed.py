"""``make seed``: the demo user can log in and has one draft, one sent and one paid invoice."""

from collections import Counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from paynudge import seed as seed_module
from paynudge.models import Client, Invoice, Reminder, User
from paynudge.reminder_enums import ReminderStatus
from support import DEFAULT_PASSWORD

EMAIL = "demo-seed@example.com"


def test_seed_creates_demo_data_once(engine: Engine, client: TestClient) -> None:
    with Session(engine, expire_on_commit=False) as session:
        assert seed_module.seed(session, EMAIL, DEFAULT_PASSWORD) is True
        assert seed_module.seed(session, EMAIL, DEFAULT_PASSWORD) is False  # idempotent

        assert len(session.scalars(select(User)).all()) == 1
        assert len(session.scalars(select(Client)).all()) == 2
        invoices = session.scalars(select(Invoice).order_by(Invoice.number)).all()
        assert Counter(i.status for i in invoices) == {"draft": 1, "sent": 1, "paid": 1}
        assert all(i.total_cents > 0 for i in invoices)
        reminders = Counter(r.status for r in session.scalars(select(Reminder)))
        assert reminders == {ReminderStatus.PENDING: 4, ReminderStatus.CANCELLED: 4}

    # The demo user logs in through the normal endpoint.
    response = client.post("/v1/auth/login", json={"email": EMAIL, "password": DEFAULT_PASSWORD})
    assert response.status_code == 200
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert len(client.get("/v1/invoices", headers=headers).json()) == 3


def test_main_reads_the_password_from_the_environment(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEMO_EMAIL", EMAIL)
    monkeypatch.setenv("DEMO_PASSWORD", DEFAULT_PASSWORD)
    assert seed_module.main() == 0
    assert seed_module.main() == 0  # second run: nothing changes
    with Session(engine) as session:
        assert len(session.scalars(select(User)).all()) == 1


def test_main_refuses_a_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_PASSWORD", "short")
    with pytest.raises(ValueError, match="demo_password"):
        seed_module.main()
