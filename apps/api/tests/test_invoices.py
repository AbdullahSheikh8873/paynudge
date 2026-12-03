"""US-03 and FR-02..FR-05 through the API, including P1-AC-07 (another user's invoice is 404)."""

import threading
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from paynudge.invoice_numbers import next_invoice_number
from paynudge.models import Client, Invoice

Headers = dict[str, str]
TODAY = datetime.now(UTC).date()
YEAR = TODAY.year


def new_client(client: TestClient, headers: Headers, name: str = "Jane Doe") -> str:
    response = client.post(
        "/v1/clients", json={"name": name, "email": "jane@acme.example"}, headers=headers
    )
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


# --- create and money (FR-04) -------------------------------------------------------------


def test_create_invoice_computes_total_in_integer_cents(client: TestClient, alice: Headers) -> None:
    invoice = new_invoice(client, alice)
    assert invoice["status"] == "draft"
    assert invoice["paused"] is False
    assert invoice["currency"] == "EUR"
    assert invoice["minor_units"] == 2
    assert invoice["issue_date"] == str(TODAY)
    assert [line["amount_cents"] for line in invoice["line_items"]] == [3630, 12000]
    assert invoice["total_cents"] == 15630
    assert isinstance(invoice["total_cents"], int)
    assert [line["quantity"] for line in invoice["line_items"]] == ["3", "1.5"]
    assert [line["position"] for line in invoice["line_items"]] == [1, 2]
    assert "public_token" not in invoice


def test_get_returns_the_same_invoice(client: TestClient, alice: Headers) -> None:
    created = new_invoice(client, alice)
    fetched = client.get(f"/v1/invoices/{created['id']}", headers=alice)
    assert fetched.status_code == 200
    assert fetched.json() == created


def test_zero_decimal_currency(client: TestClient, alice: Headers) -> None:
    invoice = new_invoice(
        client,
        alice,
        currency="jpy",
        line_items=[{"description": "Translation", "quantity": "2", "unit_price_cents": 15000}],
    )
    assert invoice["currency"] == "JPY"
    assert invoice["minor_units"] == 0
    assert invoice["total_cents"] == 30000  # 30,000 yen: the minor unit of JPY is the yen


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("unit_price_cents", 10.5),  # a float amount
        ("unit_price_cents", 10.0),  # even a "whole" float
        ("unit_price_cents", "1050"),  # a string amount
        ("unit_price_cents", -1),
        ("unit_price_cents", 10**12 + 1),
        ("quantity", 1.5),  # a JSON float quantity: must be sent as "1.5"
        ("quantity", "0"),
        ("quantity", "-1"),
        ("quantity", "1.0001"),  # more than 3 decimal places
        ("quantity", True),
        ("description", ""),
    ],
)
def test_invalid_line_item_is_422(
    client: TestClient, alice: Headers, field: str, value: Any
) -> None:
    line = {"description": "Work", "quantity": "1", "unit_price_cents": 100, field: value}
    body = invoice_body(new_client(client, alice), line_items=[line])
    assert client.post("/v1/invoices", json=body, headers=alice).status_code == 422


@pytest.mark.parametrize(
    "overrides",
    [
        {"currency": "XYZ"},  # not ISO 4217
        {"currency": "XTS"},  # ISO 4217 testing code, not a currency
        {"currency": "EURO"},
        {"line_items": []},
        {"due_date": str(TODAY - timedelta(days=1)), "issue_date": str(TODAY)},
        {"total_cents": 1},  # the total is always computed by the server
        {"status": "paid"},
        {"user_id": str(uuid.uuid4())},
    ],
)
def test_invalid_invoice_is_422(
    client: TestClient, alice: Headers, overrides: dict[str, Any]
) -> None:
    body = invoice_body(new_client(client, alice), **overrides)
    assert client.post("/v1/invoices", json=body, headers=alice).status_code == 422


def test_too_many_line_items_is_422(client: TestClient, alice: Headers) -> None:
    line = {"description": "x", "quantity": "1", "unit_price_cents": 1}
    body = invoice_body(new_client(client, alice), line_items=[line] * 101)
    assert client.post("/v1/invoices", json=body, headers=alice).status_code == 422


def test_past_due_date_is_allowed(client: TestClient, alice: Headers) -> None:
    # Needed for P1-AC-02 (an invoice that is already overdue).
    invoice = new_invoice(
        client,
        alice,
        issue_date=str(TODAY - timedelta(days=30)),
        due_date=str(TODAY - timedelta(days=1)),
    )
    assert invoice["due_date"] == str(TODAY - timedelta(days=1))


def test_database_has_no_floating_point_columns(engine: Engine) -> None:
    with engine.connect() as connection:
        float_columns = connection.execute(
            text(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND data_type IN ('real', 'double precision')"
            )
        ).all()
        money_types = dict(
            connection.execute(
                text(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE column_name IN ('total_cents', 'unit_price_cents')"
                )
            ).all()
        )
    assert float_columns == []
    assert money_types == {"total_cents": "bigint", "unit_price_cents": "bigint"}


# --- numbering (FR-03) --------------------------------------------------------------------


def test_numbers_are_sequential_per_user(client: TestClient, alice: Headers, bob: Headers) -> None:
    client_id = new_client(client, alice)
    numbers = [new_invoice(client, alice, client_id=client_id)["number"] for _ in range(3)]
    assert numbers == [f"INV-{YEAR}-0001", f"INV-{YEAR}-0002", f"INV-{YEAR}-0003"]
    assert new_invoice(client, bob)["number"] == f"INV-{YEAR}-0001"  # Bob has his own sequence


def test_numbering_restarts_each_year(client: TestClient, alice: Headers) -> None:
    client_id = new_client(client, alice)
    new_invoice(client, alice, client_id=client_id)
    last_year = new_invoice(
        client,
        alice,
        client_id=client_id,
        issue_date=f"{YEAR - 1}-06-01",
        due_date=f"{YEAR - 1}-06-15",
    )
    assert last_year["number"] == f"INV-{YEAR - 1}-0001"


def test_numbering_continues_past_9999(engine: Engine, register_user: Any) -> None:
    user_id = uuid.UUID(register_user()["id"])
    with Session(engine) as session:
        client = Client(user_id=user_id, name="C", email="c@example.com")
        session.add(client)
        session.flush()
        session.add(
            Invoice(
                user_id=user_id,
                client_id=client.id,
                number=f"INV-{YEAR}-9999",
                currency="EUR",
                total_cents=0,
                issue_date=TODAY,
                due_date=TODAY,
            )
        )
        session.flush()
        assert next_invoice_number(session, user_id, YEAR) == f"INV-{YEAR}-10000"


def test_concurrent_creation_waits_for_the_lock(engine: Engine, register_user: Any) -> None:
    """A second transaction cannot read the highest number until the first one commits."""
    user_id = uuid.UUID(register_user()["id"])
    with Session(engine) as setup:
        client = Client(user_id=user_id, name="C", email="c@example.com")
        setup.add(client)
        setup.commit()
        client_id = client.id

    first = Session(engine)
    number = next_invoice_number(first, user_id, YEAR)  # takes the lock on the user row
    first.add(
        Invoice(
            user_id=user_id,
            client_id=client_id,
            number=number,
            currency="EUR",
            total_cents=0,
            issue_date=TODAY,
            due_date=TODAY,
        )
    )
    first.flush()

    result: dict[str, str] = {}

    def second_request() -> None:
        with Session(engine) as second:
            result["number"] = next_invoice_number(second, user_id, YEAR)
            second.rollback()

    thread = threading.Thread(target=second_request)
    thread.start()
    time.sleep(0.5)
    assert thread.is_alive(), "the second transaction should be waiting for the row lock"

    first.commit()
    first.close()
    thread.join(timeout=5)
    assert number == f"INV-{YEAR}-0001"
    assert result["number"] == f"INV-{YEAR}-0002"


# --- editing drafts -----------------------------------------------------------------------


def test_patch_replaces_line_items_and_recomputes_total(client: TestClient, alice: Headers) -> None:
    invoice = new_invoice(client, alice)
    response = client.patch(
        f"/v1/invoices/{invoice['id']}",
        json={"line_items": [{"description": "Flat fee", "quantity": "1", "unit_price_cents": 5}]},
        headers=alice,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_cents"] == 5
    assert [line["description"] for line in body["line_items"]] == ["Flat fee"]
    assert body["number"] == invoice["number"]


def test_patch_changes_only_the_fields_sent(client: TestClient, alice: Headers) -> None:
    invoice = new_invoice(client, alice)
    new_due = str(TODAY + timedelta(days=30))
    body = client.patch(
        f"/v1/invoices/{invoice['id']}", json={"due_date": new_due}, headers=alice
    ).json()
    assert body["due_date"] == new_due
    assert body["total_cents"] == invoice["total_cents"]
    assert body["line_items"] == invoice["line_items"]


def test_patch_client_currency_and_issue_date(client: TestClient, alice: Headers) -> None:
    invoice = new_invoice(client, alice)
    other_client = new_client(client, alice, name="Other Client")
    issue = str(TODAY - timedelta(days=2))
    body = client.patch(
        f"/v1/invoices/{invoice['id']}",
        json={"client_id": other_client, "currency": "usd", "issue_date": issue},
        headers=alice,
    ).json()
    assert body["client_id"] == other_client
    assert body["currency"] == "USD"
    assert body["issue_date"] == issue
    assert body["total_cents"] == invoice["total_cents"]  # amounts are minor units of any currency


@pytest.mark.parametrize(
    "payload",
    [
        {"currency": None},
        {"due_date": str(TODAY - timedelta(days=1))},  # before the issue date
        {"line_items": []},
        {"status": "paid"},  # status only changes through the action endpoints (PR 5)
    ],
)
def test_invalid_patch_is_422(client: TestClient, alice: Headers, payload: dict[str, Any]) -> None:
    invoice = new_invoice(client, alice)
    response = client.patch(f"/v1/invoices/{invoice['id']}", json=payload, headers=alice)
    assert response.status_code == 422


@pytest.mark.parametrize("current", ["sent", "paid", "overdue"])
def test_only_drafts_can_be_edited(
    client: TestClient, alice: Headers, engine: Engine, current: str
) -> None:
    invoice = new_invoice(client, alice)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE invoices SET status = :s WHERE id = :id"),
            {"s": current, "id": invoice["id"]},
        )
    response = client.patch(
        f"/v1/invoices/{invoice['id']}", json={"due_date": str(TODAY)}, headers=alice
    )
    assert response.status_code == 409


def test_archived_client_cannot_get_a_new_invoice(client: TestClient, alice: Headers) -> None:
    client_id = new_client(client, alice)
    client.delete(f"/v1/clients/{client_id}", headers=alice)
    response = client.post("/v1/invoices", json=invoice_body(client_id), headers=alice)
    assert response.status_code == 409


def test_list_and_filter_by_status(client: TestClient, alice: Headers, engine: Engine) -> None:
    client_id = new_client(client, alice)
    first = new_invoice(client, alice, client_id=client_id)
    second = new_invoice(client, alice, client_id=client_id)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE invoices SET status = 'sent' WHERE id = :id"), {"id": first["id"]}
        )
    everything = client.get("/v1/invoices", headers=alice).json()
    assert [i["number"] for i in everything] == [second["number"], first["number"]]
    assert "line_items" not in everything[0]
    drafts = client.get("/v1/invoices", params={"status": "draft"}, headers=alice).json()
    assert [i["id"] for i in drafts] == [second["id"]]
    assert client.get("/v1/invoices", params={"status": "nope"}, headers=alice).status_code == 422


# --- tenant scoping: P1-AC-07 -------------------------------------------------------------


def test_p1_ac_07_other_users_invoice_is_404(
    client: TestClient, alice: Headers, bob: Headers
) -> None:
    """Logged in as user A, requesting user B's invoice by id returns 404."""
    bobs_invoice = new_invoice(client, bob)
    response = client.get(f"/v1/invoices/{bobs_invoice['id']}", headers=alice)
    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}


def test_other_users_invoice_cannot_be_edited(
    client: TestClient, alice: Headers, bob: Headers
) -> None:
    bobs_invoice = new_invoice(client, bob)
    response = client.patch(
        f"/v1/invoices/{bobs_invoice['id']}", json={"currency": "USD"}, headers=alice
    )
    assert response.status_code == 404
    unchanged = client.get(f"/v1/invoices/{bobs_invoice['id']}", headers=bob).json()
    assert unchanged["currency"] == "EUR"


def test_other_users_invoices_are_not_listed(
    client: TestClient, alice: Headers, bob: Headers
) -> None:
    new_invoice(client, bob)
    assert client.get("/v1/invoices", headers=alice).json() == []


def test_cannot_invoice_another_users_client(
    client: TestClient, alice: Headers, bob: Headers
) -> None:
    bobs_client = new_client(client, bob)
    response = client.post("/v1/invoices", json=invoice_body(bobs_client), headers=alice)
    assert response.status_code == 404


def test_cannot_move_a_draft_to_another_users_client(
    client: TestClient, alice: Headers, bob: Headers
) -> None:
    invoice = new_invoice(client, alice)
    bobs_client = new_client(client, bob)
    response = client.patch(
        f"/v1/invoices/{invoice['id']}", json={"client_id": bobs_client}, headers=alice
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/invoices"),
        ("POST", "/v1/invoices"),
        ("GET", f"/v1/invoices/{uuid.uuid4()}"),
        ("PATCH", f"/v1/invoices/{uuid.uuid4()}"),
    ],
)
def test_every_invoices_endpoint_requires_login(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401


def test_due_date_type_is_a_date(client: TestClient, alice: Headers) -> None:
    invoice = new_invoice(client, alice)
    assert date.fromisoformat(invoice["due_date"])
