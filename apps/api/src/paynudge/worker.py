"""Reminder worker (FR-09, FR-11, spec Section 3.7, ADR 0010).

Run ``python -m paynudge.worker``. It takes reminder ids from the Redis list with ``BLPOP`` and
handles each one in **one database transaction**:

1. lock the reminder row with ``SELECT ... FOR UPDATE`` (a second worker holding the same id
   waits here until the first one commits);
2. if the row is not ``queued`` any more (already ``sent``, ``cancelled``, ``failed``, or back
   to ``pending`` for a retry), do nothing: this is what makes a duplicate message harmless;
3. if the invoice is paid, paused or otherwise closed, cancel the reminder without sending;
4. otherwise send the email, mark the reminder ``sent`` and commit.

On a failed send the worker increments ``attempts`` and stores the error type in
``last_error``. Below ``REMINDER_MAX_ATTEMPTS`` (5) the reminder goes back to ``pending`` with a
growing delay and the scheduler queues it again; at 5 it becomes ``failed`` (FR-11).

Honest limit (ADR 0010): if the process dies after the mail service accepted the email but
before the commit, the row is still ``queued`` and that one reminder can be sent again. Duplicate
*queue messages* can never cause a second email.
"""

import logging
import sys
import threading
import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from paynudge.config import Settings, get_settings
from paynudge.db import build_engine
from paynudge.email_content import public_link, reminder_email
from paynudge.heartbeat import beat
from paynudge.invoice_status import OPEN_STATUSES
from paynudge.lifecycle import Clock, stop_event_on_signals, utc_now
from paynudge.logs import configure_logging
from paynudge.mailer import EmailSender, EmailSendError, build_sender
from paynudge.models import Client, Invoice, Reminder, User
from paynudge.queue import build_redis, pop_reminder
from paynudge.reminder_enums import ReminderStatus

log = logging.getLogger("paynudge.worker")

MAX_RETRY_DELAY = timedelta(hours=24)


class Outcome(StrEnum):
    SENT = "sent"
    DUPLICATE = "duplicate"  # the row was not queued: nothing to do (FR-09)
    MISSING = "missing"  # no such reminder (invoice deleted, or a malformed message)
    CANCELLED = "cancelled"  # the invoice is paid, paused or closed: not sent
    RETRY = "retry"  # the send failed; back to pending with a delay
    FAILED = "failed"  # the send failed for the last time (FR-11)


def retry_delay(attempts: int, base_seconds: int) -> timedelta:
    """Delay after the n-th failed attempt: base, 2x base, 4x base, ... at most 24 hours."""
    return min(timedelta(seconds=base_seconds * 2 ** (attempts - 1)), MAX_RETRY_DELAY)


def _error_name(exc: Exception) -> str:
    # EmailSendError's message is already just the error type; never store addresses or text.
    return str(exc) if isinstance(exc, EmailSendError) else type(exc).__name__


def handle_reminder(
    engine: Engine,
    sender: EmailSender,
    settings: Settings,
    reminder_id: uuid.UUID,
    now: datetime,
) -> Outcome:
    """Process one reminder id. Safe to call any number of times for the same id."""
    with Session(engine, expire_on_commit=False) as session, session.begin():
        reminder = session.scalar(
            select(Reminder)
            .where(Reminder.id == reminder_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if reminder is None:
            return Outcome.MISSING
        if reminder.status != ReminderStatus.QUEUED:
            return Outcome.DUPLICATE

        # Read, not locked: the API locks the invoice first and the reminders second, so taking
        # the invoice lock here (after the reminder lock) could deadlock with mark-paid.
        invoice = session.get(Invoice, reminder.invoice_id)
        if (
            invoice is None
            or invoice.status not in OPEN_STATUSES
            or invoice.paused
            or invoice.public_token is None
        ):
            reminder.status = ReminderStatus.CANCELLED
            return Outcome.CANCELLED

        client = session.get(Client, invoice.client_id)
        user = session.get(User, invoice.user_id)
        if client is None or user is None:  # pragma: no cover  # foreign keys prevent this
            reminder.status = ReminderStatus.CANCELLED
            return Outcome.CANCELLED

        link = public_link(settings.public_base_url, invoice.public_token)
        email = reminder_email(invoice, client, user, link, now.astimezone(UTC).date())
        reminder.attempts += 1
        try:
            sender.send(email)
        except Exception as exc:  # any failure of the mail service counts as one attempt
            reminder.last_error = _error_name(exc)
            if reminder.attempts >= settings.reminder_max_attempts:
                reminder.status = ReminderStatus.FAILED
                return Outcome.FAILED
            reminder.status = ReminderStatus.PENDING
            reminder.queued_at = None
            reminder.next_attempt_at = now + retry_delay(
                reminder.attempts, settings.retry_base_seconds
            )
            return Outcome.RETRY

        reminder.status = ReminderStatus.SENT
        reminder.sent_at = now
        reminder.next_attempt_at = None
        return Outcome.SENT


def handle_message(
    engine: Engine, sender: EmailSender, settings: Settings, raw: str, now: datetime
) -> Outcome:
    try:
        reminder_id = uuid.UUID(raw)
    except ValueError:
        log.warning("ignored a queue message that is not a reminder id")
        return Outcome.MISSING
    outcome = handle_reminder(engine, sender, settings, reminder_id, now)
    level = logging.WARNING if outcome in (Outcome.RETRY, Outcome.FAILED) else logging.INFO
    log.log(level, "reminder handled", extra={"reminder_id": raw, "outcome": outcome.value})
    return outcome


def run_forever(
    engine: Engine,
    redis: Redis,
    sender: EmailSender,
    settings: Settings,
    stop: threading.Event,
    clock: Clock = utc_now,
) -> None:
    """Take ids from the queue until ``stop`` is set. One bad message never stops the loop."""
    while not stop.is_set():
        try:
            raw = pop_reminder(redis, settings.reminder_queue, settings.worker_poll_seconds)
        except RedisError:
            # No heartbeat while Redis is down, so the container becomes unhealthy.
            log.warning("cannot read the reminder queue; trying again")
            stop.wait(settings.worker_poll_seconds)
            continue
        beat(settings.heartbeat_file)
        if raw is None:
            continue
        try:
            handle_message(engine, sender, settings, raw, clock())
        except Exception:
            # The transaction was rolled back; the row is still queued and the scheduler
            # pushes it again after REQUEUE_AFTER_SECONDS.
            log.exception("reminder could not be handled", extra={"reminder_id": raw})


def main() -> int:
    settings = get_settings()
    configure_logging(settings.service_name, settings.log_level)
    engine = build_engine(settings)
    # BLPOP blocks for worker_poll_seconds, so the socket timeout must be longer than that.
    redis = build_redis(
        settings,
        socket_timeout=settings.worker_poll_seconds + settings.readiness_timeout_seconds,
    )
    sender = build_sender(settings)
    stop = stop_event_on_signals()
    log.info("worker started", extra={"email_backend": settings.email_backend})
    try:
        run_forever(engine, redis, sender, settings, stop)
    finally:
        redis.close()
        engine.dispose()
    log.info("worker stopped")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
