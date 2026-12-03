"""Reminder schedule and the database operations that create, cancel and restore reminders.

US-06 / FR-07: sending an invoice creates exactly one reminder per kind, 3 days before the due
date, on the due date, and 3 and 7 days after it, each at 09:00 UTC. The table has
``UNIQUE (invoice_id, kind)`` and rows are inserted with ``ON CONFLICT DO NOTHING``, so a second
attempt to create them (a retried request, two clicks) can never produce a second row, and
therefore never a second email for the same reminder.

FR-10: marking an invoice paid or pausing it cancels every reminder that has not been sent yet,
``pending`` *and* ``queued``. The worker (PR 6) sends a reminder only while it is ``queued``, so
one that is cancelled after it was queued is skipped.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from paynudge.models import Reminder
from paynudge.reminder_enums import ReminderKind, ReminderStatus

SEND_TIME = time(9, 0, tzinfo=UTC)

# Days relative to the due date (FR-07).
OFFSET_DAYS: dict[ReminderKind, int] = {
    ReminderKind.BEFORE_3D: -3,
    ReminderKind.DUE: 0,
    ReminderKind.AFTER_3D: 3,
    ReminderKind.AFTER_7D: 7,
}

# Not yet sent, so still cancellable.
UNSENT = (ReminderStatus.PENDING, ReminderStatus.QUEUED)


def scheduled_for(due_date: date, kind: ReminderKind) -> datetime:
    return datetime.combine(due_date + timedelta(days=OFFSET_DAYS[kind]), SEND_TIME)


def create_reminders(session: Session, invoice_id: uuid.UUID, due_date: date) -> int:
    """Insert the four reminders of an invoice. Returns how many rows were new (0 to 4)."""
    rows = [
        {
            "invoice_id": invoice_id,
            "kind": kind,
            "scheduled_for": scheduled_for(due_date, kind),
            "status": ReminderStatus.PENDING,
        }
        for kind in ReminderKind
    ]
    statement = (
        insert(Reminder)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["invoice_id", "kind"])
        .returning(Reminder.id)
    )
    return len(session.execute(statement).all())


def cancel_reminders(session: Session, invoice_id: uuid.UUID) -> int:
    """FR-10: cancel every reminder of the invoice that has not been sent. Returns the count."""
    statement = (
        update(Reminder)
        .where(Reminder.invoice_id == invoice_id, Reminder.status.in_(UNSENT))
        .values(status=ReminderStatus.CANCELLED)
    )
    return session.execute(statement, execution_options={"synchronize_session": False}).rowcount


def restore_reminders(session: Session, invoice_id: uuid.UUID, now: datetime) -> int:
    """Resume: cancelled reminders that are still in the future become pending again.

    Reminders whose time has passed stay cancelled, so resuming never sends a burst of late
    reminders at once.
    """
    statement = (
        update(Reminder)
        .where(
            Reminder.invoice_id == invoice_id,
            Reminder.status == ReminderStatus.CANCELLED,
            Reminder.scheduled_for > now,
        )
        .values(status=ReminderStatus.PENDING)
    )
    return session.execute(statement, execution_options={"synchronize_session": False}).rowcount
