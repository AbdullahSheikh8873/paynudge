"""Reminder scheduler (FR-08, spec Section 3.7, ADR 0010).

Run ``python -m paynudge.scheduler`` to repeat every ``SCHEDULER_INTERVAL_SECONDS`` (15 minutes),
or ``python -m paynudge.scheduler --once`` for a single run.

Each run:

1. **Overdue.** Sent invoices whose due date (UTC) has passed become ``overdue``, through the
   FR-05 status machine.
2. **Queue.** Due reminders that have not been sent are locked with
   ``SELECT ... FOR UPDATE SKIP LOCKED``: rows another scheduler or a worker is holding are
   skipped instead of waited for, so two schedulers never queue the same row twice. Per invoice,
   only the **latest** due reminder is sent; older due ones are cancelled, so a client never
   gets a burst of reminders (ADR 0010). The chosen rows become ``queued`` and the transaction
   commits.
3. **Push.** Only after that commit are the ids pushed onto the Redis list, so the worker can
   never pop an id whose row is not ``queued`` yet. A queued row that has not been handled for
   ``REQUEUE_AFTER_SECONDS`` is pushed again, in case its message was lost. A second message
   for the same reminder is harmless: the worker locks the row and sends only while it is
   ``queued`` (FR-09).
"""

import argparse
import logging
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine, and_, exists, or_, select, update
from sqlalchemy.orm import Session, aliased, lazyload

from paynudge.config import Settings, get_settings
from paynudge.db import build_engine
from paynudge.heartbeat import beat
from paynudge.invoice_status import OPEN_STATUSES, InvoiceStatus, ensure_transition
from paynudge.lifecycle import Clock, stop_event_on_signals, utc_now
from paynudge.logs import configure_logging
from paynudge.models import Invoice, Reminder
from paynudge.queue import build_redis, push_reminders
from paynudge.reminder_enums import ReminderStatus
from paynudge.reminders import UNSENT

log = logging.getLogger("paynudge.scheduler")

RETRY_AFTER_FAILURE_SECONDS = 30
BEAT_EVERY_SECONDS = 30


@dataclass
class RunResult:
    overdue: int = 0  # invoices that became overdue
    superseded: int = 0  # older due reminders cancelled by the "latest only" rule
    closed: int = 0  # reminders of a paid, paused or draft invoice, cancelled defensively
    queued: list[uuid.UUID] = field(default_factory=list)  # pending -> queued in this run
    requeued: list[uuid.UUID] = field(default_factory=list)  # stale queued rows pushed again

    @property
    def to_push(self) -> list[uuid.UUID]:
        return [*self.queued, *self.requeued]


def mark_overdue(session: Session, today: date) -> int:
    """FR-05 ``sent -> overdue`` for every sent invoice whose due date is before ``today``."""
    invoices = session.scalars(
        select(Invoice)
        .where(Invoice.status == InvoiceStatus.SENT, Invoice.due_date < today)
        .options(lazyload(Invoice.line_items))
        .with_for_update(skip_locked=True)  # an invoice the API is changing is done next run
    ).all()
    for invoice in invoices:
        ensure_transition(invoice.status, InvoiceStatus.OVERDUE)
        invoice.status = InvoiceStatus.OVERDUE
    return len(invoices)


def queue_due_reminders(
    session: Session, now: datetime, settings: Settings, result: RunResult
) -> None:
    """Lock due reminders, apply the "latest only" rule and mark the chosen ones ``queued``."""
    later = aliased(Reminder)
    # Another reminder of the same invoice is also due and is later: this one is superseded.
    has_later_due = exists().where(
        later.invoice_id == Reminder.invoice_id,
        later.scheduled_for > Reminder.scheduled_for,
        later.scheduled_for <= now,
    )
    due_unsent = and_(Reminder.status.in_(UNSENT), Reminder.scheduled_for <= now)

    superseded = session.scalars(
        select(Reminder.id).where(due_unsent, has_later_due).with_for_update(skip_locked=True)
    ).all()
    if superseded:
        session.execute(
            update(Reminder)
            .where(Reminder.id.in_(superseded))
            .values(status=ReminderStatus.CANCELLED),
            execution_options={"synchronize_session": False},
        )
    result.superseded = len(superseded)

    stale_before = now - timedelta(seconds=settings.requeue_after_seconds)
    ready = or_(
        and_(
            Reminder.status == ReminderStatus.PENDING,
            or_(Reminder.next_attempt_at.is_(None), Reminder.next_attempt_at <= now),
        ),
        and_(
            Reminder.status == ReminderStatus.QUEUED,
            or_(Reminder.queued_at.is_(None), Reminder.queued_at <= stale_before),
        ),
    )
    rows = session.execute(
        select(Reminder, Invoice.status, Invoice.paused)
        .join(Invoice, Invoice.id == Reminder.invoice_id)
        .where(due_unsent, ~has_later_due, ready)
        .order_by(Reminder.scheduled_for, Reminder.id)
        .limit(settings.scheduler_batch_size)
        .with_for_update(of=Reminder, skip_locked=True)
    ).all()
    for reminder, invoice_status, paused in rows:
        if invoice_status not in OPEN_STATUSES or paused:
            # Mark-paid and pause already cancel reminders (FR-10); this is a safety net.
            reminder.status = ReminderStatus.CANCELLED
            result.closed += 1
        elif reminder.status == ReminderStatus.PENDING:
            reminder.status = ReminderStatus.QUEUED
            reminder.queued_at = now
            reminder.next_attempt_at = None
            result.queued.append(reminder.id)
        else:  # queued, but its message seems lost
            reminder.queued_at = now
            result.requeued.append(reminder.id)


def _forget_push(engine: Engine, reminder_ids: list[uuid.UUID]) -> None:
    """After a failed push, clear ``queued_at`` so the next run pushes these ids at once."""
    with Session(engine) as session, session.begin():
        session.execute(
            update(Reminder)
            .where(Reminder.id.in_(reminder_ids), Reminder.status == ReminderStatus.QUEUED)
            .values(queued_at=None),
            execution_options={"synchronize_session": False},
        )


def run_once(engine: Engine, redis: Redis, settings: Settings, now: datetime) -> RunResult:
    result = RunResult()
    with Session(engine) as session, session.begin():
        result.overdue = mark_overdue(session, now.astimezone(UTC).date())
    with Session(engine) as session, session.begin():
        queue_due_reminders(session, now, settings, result)

    try:
        push_reminders(redis, settings.reminder_queue, result.to_push)
    except RedisError:
        _forget_push(engine, result.to_push)
        raise
    log.info(
        "scheduler run",
        extra={
            "invoices_overdue": result.overdue,
            "reminders_queued": len(result.queued),
            "reminders_requeued": len(result.requeued),
            "reminders_superseded": result.superseded,
            "reminders_closed": result.closed,
        },
    )
    return result


def run_forever(
    engine: Engine,
    redis: Redis,
    settings: Settings,
    stop: threading.Event,
    clock: Clock = utc_now,
) -> None:
    """Run now, then every ``scheduler_interval_seconds`` until ``stop`` is set."""
    while not stop.is_set():
        try:
            run_once(engine, redis, settings, clock())
        except Exception:
            # Database or Redis unavailable: no heartbeat, so the container becomes unhealthy.
            log.exception("scheduler run failed; trying again soon")
            stop.wait(RETRY_AFTER_FAILURE_SECONDS)
            continue
        beat(settings.heartbeat_file)
        deadline = time.monotonic() + settings.scheduler_interval_seconds
        while not stop.is_set() and (remaining := deadline - time.monotonic()) > 0:
            stop.wait(min(remaining, BEAT_EVERY_SECONDS))
            beat(settings.heartbeat_file)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scheduler", description="Queue due reminders.")
    parser.add_argument("--once", action="store_true", help="run once, then exit")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.service_name, settings.log_level)
    engine = build_engine(settings)
    redis = build_redis(settings)
    try:
        if args.once:
            run_once(engine, redis, settings, utc_now())
            return 0
        stop = stop_event_on_signals()
        log.info(
            "scheduler started", extra={"interval_seconds": settings.scheduler_interval_seconds}
        )
        run_forever(engine, redis, settings, stop)
        log.info("scheduler stopped")
        return 0
    finally:
        redis.close()
        engine.dispose()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
