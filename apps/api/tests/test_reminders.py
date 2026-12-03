"""FR-07, FR-09 and FR-10 at the database level: the schedule, UNIQUE (invoice_id, kind), and the
cancel and restore rules."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from paynudge.models import Reminder
from paynudge.reminder_enums import ReminderKind, ReminderStatus
from paynudge.reminders import (
    cancel_reminders,
    create_reminders,
    restore_reminders,
    scheduled_for,
)
from support import Headers, new_invoice

DUE = date(2026, 12, 20)


@pytest.fixture
def invoice_id(client: TestClient, alice: Headers) -> uuid.UUID:
    return uuid.UUID(new_invoice(client, alice)["id"])


def statuses(session: Session, invoice_id: uuid.UUID) -> dict[ReminderKind, ReminderStatus]:
    rows = session.execute(
        select(Reminder.kind, Reminder.status).where(Reminder.invoice_id == invoice_id)
    )
    return {kind: status for kind, status in rows}


def set_status(session: Session, invoice_id: uuid.UUID, kind: str, status: str) -> None:
    session.execute(
        text("UPDATE reminders SET status = :s WHERE invoice_id = :i AND kind = :k"),
        {"s": status, "i": invoice_id, "k": kind},
    )


# --- schedule (US-06, FR-07) --------------------------------------------------------------


def test_schedule_is_minus_3_0_plus_3_plus_7_days_at_0900_utc() -> None:
    assert {kind: scheduled_for(DUE, kind) for kind in ReminderKind} == {
        ReminderKind.BEFORE_3D: datetime(2026, 12, 17, 9, 0, tzinfo=UTC),
        ReminderKind.DUE: datetime(2026, 12, 20, 9, 0, tzinfo=UTC),
        ReminderKind.AFTER_3D: datetime(2026, 12, 23, 9, 0, tzinfo=UTC),
        ReminderKind.AFTER_7D: datetime(2026, 12, 27, 9, 0, tzinfo=UTC),
    }


def test_schedule_crosses_month_and_year_ends() -> None:
    assert scheduled_for(date(2026, 12, 30), ReminderKind.AFTER_7D) == datetime(
        2027, 1, 6, 9, 0, tzinfo=UTC
    )
    assert scheduled_for(date(2027, 3, 1), ReminderKind.BEFORE_3D) == datetime(
        2027, 2, 26, 9, 0, tzinfo=UTC
    )


# --- idempotency: UNIQUE (invoice_id, kind) (FR-09) -----------------------------------------


def test_create_reminders_twice_still_leaves_four_rows(
    engine: Engine, invoice_id: uuid.UUID
) -> None:
    with Session(engine) as session:
        assert create_reminders(session, invoice_id, DUE) == 4
        assert create_reminders(session, invoice_id, DUE) == 0  # ON CONFLICT DO NOTHING
        session.commit()
        count = session.scalar(select(func.count()).where(Reminder.invoice_id == invoice_id))
        assert count == 4
        assert set(statuses(session, invoice_id).values()) == {ReminderStatus.PENDING}


def test_database_rejects_a_duplicate_invoice_and_kind(
    engine: Engine, invoice_id: uuid.UUID
) -> None:
    """The guarantee does not depend on the application: a plain INSERT is refused too."""
    insert = text(
        "INSERT INTO reminders (invoice_id, kind, scheduled_for) VALUES (:i, 'due', now())"
    )
    with engine.begin() as connection:
        connection.execute(insert, {"i": invoice_id})
    with (
        pytest.raises(IntegrityError, match="uq_reminders_invoice_id_kind"),
        engine.begin() as connection,
    ):
        connection.execute(insert, {"i": invoice_id})


def test_reminders_are_deleted_with_their_invoice(engine: Engine, invoice_id: uuid.UUID) -> None:
    with Session(engine) as session:
        create_reminders(session, invoice_id, DUE)
        session.execute(text("DELETE FROM invoices WHERE id = :i"), {"i": invoice_id})
        session.commit()
        assert session.scalar(select(func.count()).select_from(Reminder)) == 0


# --- cancel and restore (FR-10) -------------------------------------------------------------


def test_cancel_covers_pending_and_queued_but_never_sent_or_failed(
    engine: Engine, invoice_id: uuid.UUID
) -> None:
    with Session(engine) as session:
        create_reminders(session, invoice_id, DUE)
        set_status(session, invoice_id, "before_3d", "sent")
        set_status(session, invoice_id, "due", "queued")
        set_status(session, invoice_id, "after_3d", "failed")
        assert cancel_reminders(session, invoice_id) == 2
        session.commit()
        assert statuses(session, invoice_id) == {
            ReminderKind.BEFORE_3D: ReminderStatus.SENT,
            ReminderKind.DUE: ReminderStatus.CANCELLED,
            ReminderKind.AFTER_3D: ReminderStatus.FAILED,
            ReminderKind.AFTER_7D: ReminderStatus.CANCELLED,
        }


def test_restore_brings_back_only_future_reminders(engine: Engine, invoice_id: uuid.UUID) -> None:
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)  # after the due reminder, before after_3d
    with Session(engine) as session:
        create_reminders(session, invoice_id, DUE)
        set_status(session, invoice_id, "before_3d", "sent")
        cancel_reminders(session, invoice_id)
        assert restore_reminders(session, invoice_id, now) == 2
        session.commit()
        assert statuses(session, invoice_id) == {
            ReminderKind.BEFORE_3D: ReminderStatus.SENT,
            ReminderKind.DUE: ReminderStatus.CANCELLED,  # missed while paused: not sent late
            ReminderKind.AFTER_3D: ReminderStatus.PENDING,
            ReminderKind.AFTER_7D: ReminderStatus.PENDING,
        }
        assert restore_reminders(session, invoice_id, now + timedelta(days=30)) == 0
