"""Constants and helpers shared by tests. Obvious test values only, never real credentials."""

import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from paynudge.mailer import EmailSendError, OutgoingEmail
from paynudge.models import Invoice, Reminder
from paynudge.reminder_enums import ReminderKind, ReminderStatus

DEFAULT_PASSWORD = "correct-horse-battery"
TODAY = datetime.now(UTC).date()

Headers = dict[str, str]


def new_client(
    client: TestClient, headers: Headers, name: str = "Jane Doe", email: str = "jane@acme.example"
) -> str:
    response = client.post("/v1/clients", json={"name": name, "email": email}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def invoice_body(client_id: str, **overrides: Any) -> dict[str, Any]:
    return {
        "client_id": client_id,
        "currency": "EUR",
        "due_date": str(TODAY + timedelta(days=14)),
        "line_items": [
            {"description": "Logo design", "quantity": "3", "unit_price_cents": 1210},
            {"description": "Consulting hours", "quantity": "1.5", "unit_price_cents": 8000},
        ],
        **overrides,
    }


def new_invoice(client: TestClient, headers: Headers, **overrides: Any) -> dict[str, Any]:
    client_id = overrides.pop("client_id", None) or new_client(client, headers)
    response = client.post(
        "/v1/invoices", json=invoice_body(client_id, **overrides), headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def act(client: TestClient, headers: Headers, invoice: dict[str, Any], action: str) -> Any:
    return client.post(f"/v1/invoices/{invoice['id']}/{action}", headers=headers)


def sent_invoice(client: TestClient, headers: Headers, **overrides: Any) -> dict[str, Any]:
    invoice = new_invoice(client, headers, **overrides)
    response = act(client, headers, invoice, "send")
    assert response.status_code == 200, response.text
    return response.json()


def reminders(engine: Engine, invoice_id: str) -> dict[ReminderKind, Reminder]:
    with Session(engine) as session:
        rows = session.scalars(select(Reminder).where(Reminder.invoice_id == uuid.UUID(invoice_id)))
        return {row.kind: row for row in rows}


def reminder_statuses(engine: Engine, invoice_id: str) -> dict[ReminderKind, ReminderStatus]:
    return {kind: row.status for kind, row in reminders(engine, invoice_id).items()}


def stored(engine: Engine, invoice_id: str) -> Invoice:
    with Session(engine) as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        assert invoice is not None
        return invoice


@dataclass
class RecordingSender:
    """An EmailSender that keeps every message in memory, or fails when told to."""

    sent: list[OutgoingEmail] = field(default_factory=list)
    fail: bool = False
    delay: float = 0.0  # seconds; widens the window in which two workers could overlap

    def send(self, email: OutgoingEmail) -> None:
        if self.delay:
            time.sleep(self.delay)
        if self.fail:
            raise EmailSendError("SMTPServerDisconnected")
        self.sent.append(email)
