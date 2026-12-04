"""US-05: the client-facing invoice view, reached with the public token and no login."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from paynudge.models import Invoice
from support import Headers, new_invoice


def token_of(engine: Engine, invoice_id: str) -> str:
    with Session(engine) as session:
        invoice = session.get(Invoice, uuid.UUID(invoice_id))
        assert invoice is not None and invoice.public_token is not None
        return invoice.public_token


def test_public_view_needs_no_login_and_shows_no_internal_data(
    client: TestClient, alice: Headers, engine: Engine
) -> None:
    invoice = new_invoice(client, alice)
    assert client.post(f"/v1/invoices/{invoice['id']}/send", headers=alice).status_code == 200

    response = client.get(f"/v1/public/invoices/{token_of(engine, invoice['id'])}")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "number": invoice["number"],
        "status": "sent",
        "from_name": "Test User",
        "client_name": "Jane Doe",
        "currency": "EUR",
        "minor_units": 2,
        "total_cents": 15630,
        "issue_date": invoice["issue_date"],
        "due_date": invoice["due_date"],
        "line_items": [
            {
                "description": "Logo design",
                "quantity": "3",
                "unit_price_cents": 1210,
                "amount_cents": 3630,
            },
            {
                "description": "Consulting hours",
                "quantity": "1.5",
                "unit_price_cents": 8000,
                "amount_cents": 12000,
            },
        ],
    }
    # No ids, no email addresses, no paused flag.
    assert invoice["id"] not in response.text
    assert invoice["client_id"] not in response.text
    assert "@" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "noindex" in response.headers["x-robots-tag"]


def test_public_view_follows_the_status(client: TestClient, alice: Headers, engine: Engine) -> None:
    invoice = new_invoice(client, alice)
    client.post(f"/v1/invoices/{invoice['id']}/send", headers=alice)
    client.post(f"/v1/invoices/{invoice['id']}/mark-paid", headers=alice)
    response = client.get(f"/v1/public/invoices/{token_of(engine, invoice['id'])}")
    assert response.json()["status"] == "paid"


@pytest.mark.parametrize(
    "token",
    [
        "x" * 43,  # well-formed but unknown
        "not-a-token",
        "a" * 500,  # longer than any real token: no database lookup
    ],
)
def test_unknown_token_is_404(client: TestClient, token: str) -> None:
    response = client.get(f"/v1/public/invoices/{token}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}
    assert response.headers["cache-control"] == "no-store"


def test_a_draft_is_never_public(client: TestClient, alice: Headers) -> None:
    """A draft has no token. Its id does not work as a token either."""
    invoice = new_invoice(client, alice)
    assert client.get(f"/v1/public/invoices/{invoice['id']}").status_code == 404
    assert client.get("/v1/public/invoices/None").status_code == 404
