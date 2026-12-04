"""Constants and helpers shared by tests. Obvious test values only, never real credentials."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from paynudge.mailer import EmailSendError, OutgoingEmail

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


@dataclass
class RecordingSender:
    """An EmailSender that keeps every message in memory, or fails when told to."""

    sent: list[OutgoingEmail] = field(default_factory=list)
    fail: bool = False

    def send(self, email: OutgoingEmail) -> None:
        if self.fail:
            raise EmailSendError("SMTPServerDisconnected")
        self.sent.append(email)
