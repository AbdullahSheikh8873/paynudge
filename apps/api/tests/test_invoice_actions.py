"""Send, mark paid, pause and resume through the API (US-04, US-07, US-09, FR-05..FR-07, FR-10)."""

import re
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from paynudge.mailer import OutgoingEmail
from paynudge.models import Invoice, Reminder
from paynudge.reminder_enums import ReminderKind, ReminderStatus
from paynudge.reminders import scheduled_for
from support import TODAY, Headers, RecordingSender, new_client, new_invoice

TOKEN = re.compile(r"/i/([A-Za-z0-9_-]{43})$", re.MULTILINE)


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


# --- send (US-04, FR-06, FR-07) -------------------------------------------------------------


def test_send_emails_the_client_and_creates_four_reminders(
    client: TestClient, alice: Headers, mailer: RecordingSender, engine: Engine
) -> None:
    client_id = new_client(client, alice, name="Jane Doe", email="jane@acme.example")
    invoice = new_invoice(client, alice, client_id=client_id)

    response = act(client, alice, invoice, "send")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "sent"
    assert body["sent_at"] is not None
    assert "public_token" not in body

    assert len(mailer.sent) == 1
    email = mailer.sent[0]
    assert email.to == "jane@acme.example"
    assert email.subject.startswith(f"Invoice {invoice['number']} from ")
    assert "156.30 EUR" in email.text
    assert email.reply_to is not None and email.reply_to.endswith("@example.com")
    match = TOKEN.search(email.text)
    assert match is not None, email.text
    assert email.text.count("http://localhost:3000/i/") == 1
    assert stored(engine, invoice["id"]).public_token == match.group(1)

    due = TODAY + timedelta(days=14)
    rows = reminders(engine, invoice["id"])
    assert set(rows) == set(ReminderKind)
    assert {kind: row.scheduled_for for kind, row in rows.items()} == {
        kind: scheduled_for(due, kind) for kind in ReminderKind
    }
    assert {row.status for row in rows.values()} == {ReminderStatus.PENDING}
    assert {row.attempts for row in rows.values()} == {0}


def test_public_token_has_256_bits_and_is_unique_per_invoice(
    client: TestClient, alice: Headers, engine: Engine
) -> None:
    tokens = {stored(engine, sent_invoice(client, alice)["id"]).public_token for _ in range(5)}
    assert len(tokens) == 5
    for token in tokens:
        assert token is not None
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)  # token_urlsafe(32): 32 random bytes


def test_sending_twice_returns_409_and_still_four_reminders(
    client: TestClient, alice: Headers, mailer: RecordingSender, engine: Engine
) -> None:
    invoice = sent_invoice(client, alice)
    token = stored(engine, invoice["id"]).public_token

    again = act(client, alice, invoice, "send")

    assert again.status_code == 409
    assert again.json() == {"detail": "Invoice is sent"}
    assert len(reminders(engine, invoice["id"])) == 4
    assert len(mailer.sent) == 1
    assert stored(engine, invoice["id"]).public_token == token  # the link keeps working


def test_two_simultaneous_sends_produce_one_email(
    client: TestClient, alice: Headers, mailer: RecordingSender, engine: Engine
) -> None:
    """Two clicks at once: the row lock makes the second request wait, then see "sent"."""
    invoice = new_invoice(client, alice)
    original_send = mailer.send

    def slow_send(email: OutgoingEmail) -> None:
        time.sleep(0.3)  # hold the lock while the other request arrives
        original_send(email)

    mailer.send = slow_send  # type: ignore[method-assign]
    codes: list[int] = []

    def click() -> None:
        codes.append(act(client, alice, invoice, "send").status_code)

    threads = [threading.Thread(target=click) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert sorted(codes) == [200, 409]
    assert len(mailer.sent) == 1
    assert len(reminders(engine, invoice["id"])) == 4


def test_failed_email_returns_502_and_leaves_a_draft(
    client: TestClient, alice: Headers, mailer: RecordingSender, engine: Engine
) -> None:
    invoice = new_invoice(client, alice)
    mailer.fail = True

    response = act(client, alice, invoice, "send")

    assert response.status_code == 502
    assert "still a draft" in response.json()["detail"]
    saved = stored(engine, invoice["id"])
    assert saved.status == "draft"
    assert saved.public_token is None
    assert saved.sent_at is None
    assert reminders(engine, invoice["id"]) == {}

    mailer.fail = False  # the mail service is back: trying again works
    assert act(client, alice, invoice, "send").status_code == 200
    assert len(reminders(engine, invoice["id"])) == 4


def test_cannot_send_to_an_archived_client(
    client: TestClient, alice: Headers, mailer: RecordingSender
) -> None:
    client_id = new_client(client, alice)
    invoice = new_invoice(client, alice, client_id=client_id)
    assert client.delete(f"/v1/clients/{client_id}", headers=alice).status_code == 204

    response = act(client, alice, invoice, "send")

    assert response.status_code == 409
    assert response.json() == {"detail": "Client is archived"}
    assert mailer.sent == []


def test_a_sent_invoice_can_no_longer_be_edited(client: TestClient, alice: Headers) -> None:
    invoice = sent_invoice(client, alice)
    response = client.patch(
        f"/v1/invoices/{invoice['id']}", json={"currency": "USD"}, headers=alice
    )
    assert response.status_code == 409


# --- mark paid (US-07, FR-05, FR-10) --------------------------------------------------------


def test_mark_paid_cancels_pending_and_queued_reminders(
    client: TestClient, alice: Headers, engine: Engine
) -> None:
    invoice = sent_invoice(client, alice)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE reminders SET status = 'queued' WHERE invoice_id = :i AND kind = 'due'"),
            {"i": invoice["id"]},
        )
        connection.execute(
            text(
                "UPDATE reminders SET status = 'sent', sent_at = now() "
                "WHERE invoice_id = :i AND kind = 'before_3d'"
            ),
            {"i": invoice["id"]},
        )

    response = act(client, alice, invoice, "mark-paid")

    assert response.status_code == 200
    assert response.json()["status"] == "paid"
    assert response.json()["paid_at"] is not None
    assert reminder_statuses(engine, invoice["id"]) == {
        ReminderKind.BEFORE_3D: ReminderStatus.SENT,  # history is kept
        ReminderKind.DUE: ReminderStatus.CANCELLED,  # was queued: the worker will skip it
        ReminderKind.AFTER_3D: ReminderStatus.CANCELLED,
        ReminderKind.AFTER_7D: ReminderStatus.CANCELLED,
    }


def test_an_overdue_invoice_can_be_marked_paid(
    client: TestClient, alice: Headers, engine: Engine
) -> None:
    invoice = sent_invoice(client, alice)
    with engine.begin() as connection:  # the scheduler does this in PR 6
        connection.execute(
            text("UPDATE invoices SET status = 'overdue' WHERE id = :i"), {"i": invoice["id"]}
        )
    assert act(client, alice, invoice, "mark-paid").json()["status"] == "paid"


@pytest.mark.parametrize("already_paid", [False, True])
def test_mark_paid_needs_a_sent_or_overdue_invoice(
    client: TestClient, alice: Headers, already_paid: bool
) -> None:
    invoice = sent_invoice(client, alice) if already_paid else new_invoice(client, alice)
    if already_paid:
        assert act(client, alice, invoice, "mark-paid").status_code == 200
    response = act(client, alice, invoice, "mark-paid")
    assert response.status_code == 409
    assert response.json() == {"detail": f"Invoice is {'paid' if already_paid else 'draft'}"}


# --- pause and resume (US-09, FR-10) --------------------------------------------------------


def test_pause_cancels_reminders_and_resume_restores_future_ones(
    client: TestClient, alice: Headers, engine: Engine
) -> None:
    # Due yesterday: the before_3d and due reminders are in the past, the other two ahead.
    invoice = sent_invoice(
        client,
        alice,
        issue_date=str(TODAY - timedelta(days=10)),
        due_date=str(TODAY - timedelta(days=1)),
    )

    paused = act(client, alice, invoice, "pause")
    assert paused.status_code == 200
    assert paused.json()["paused"] is True
    assert set(reminder_statuses(engine, invoice["id"]).values()) == {ReminderStatus.CANCELLED}

    resumed = act(client, alice, invoice, "resume")
    assert resumed.status_code == 200
    assert resumed.json()["paused"] is False
    assert reminder_statuses(engine, invoice["id"]) == {
        ReminderKind.BEFORE_3D: ReminderStatus.CANCELLED,  # missed while paused
        ReminderKind.DUE: ReminderStatus.CANCELLED,
        ReminderKind.AFTER_3D: ReminderStatus.PENDING,
        ReminderKind.AFTER_7D: ReminderStatus.PENDING,
    }


def test_pause_and_resume_twice_change_nothing(
    client: TestClient, alice: Headers, engine: Engine
) -> None:
    invoice = sent_invoice(client, alice)
    assert act(client, alice, invoice, "resume").json()["paused"] is False  # not paused: no-op
    assert set(reminder_statuses(engine, invoice["id"]).values()) == {ReminderStatus.PENDING}
    act(client, alice, invoice, "pause")
    again = act(client, alice, invoice, "pause")
    assert again.status_code == 200
    assert again.json()["paused"] is True


def test_resume_after_payment_restores_nothing(
    client: TestClient, alice: Headers, engine: Engine
) -> None:
    invoice = sent_invoice(client, alice)
    act(client, alice, invoice, "pause")
    act(client, alice, invoice, "mark-paid")

    response = act(client, alice, invoice, "resume")

    assert response.status_code == 409
    assert set(reminder_statuses(engine, invoice["id"]).values()) == {ReminderStatus.CANCELLED}


@pytest.mark.parametrize("action", ["pause", "resume"])
def test_a_draft_has_no_reminders_to_pause(client: TestClient, alice: Headers, action: str) -> None:
    response = act(client, alice, new_invoice(client, alice), action)
    assert response.status_code == 409
    assert response.json() == {"detail": "Only sent or overdue invoices have reminders"}


# --- tenant scoping (FR-02) and authentication ----------------------------------------------


@pytest.mark.parametrize("action", ["send", "mark-paid", "pause", "resume"])
def test_another_users_invoice_is_404_and_unchanged(
    client: TestClient,
    alice: Headers,
    bob: Headers,
    mailer: RecordingSender,
    engine: Engine,
    action: str,
) -> None:
    invoice = new_invoice(client, alice) if action == "send" else sent_invoice(client, alice)
    emails_before = len(mailer.sent)
    before = stored(engine, invoice["id"])

    response = act(client, bob, invoice, action)

    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}
    after = stored(engine, invoice["id"])
    assert (after.status, after.paused, after.public_token) == (
        before.status,
        before.paused,
        before.public_token,
    )
    assert len(mailer.sent) == emails_before


@pytest.mark.parametrize("action", ["send", "mark-paid", "pause", "resume"])
def test_actions_need_a_login(client: TestClient, action: str) -> None:
    response = client.post(f"/v1/invoices/{uuid.uuid4()}/{action}")
    assert response.status_code == 401


def test_unknown_invoice_is_404(client: TestClient, alice: Headers) -> None:
    assert act(client, alice, {"id": str(uuid.uuid4())}, "send").status_code == 404


def test_sent_at_is_recent(client: TestClient, alice: Headers) -> None:
    sent_at = datetime.fromisoformat(sent_invoice(client, alice)["sent_at"])
    assert abs(datetime.now(UTC) - sent_at) < timedelta(minutes=1)
