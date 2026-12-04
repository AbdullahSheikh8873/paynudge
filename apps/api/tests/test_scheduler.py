"""The scheduler (FR-08, FR-05 sent -> overdue, ADR 0010): FOR UPDATE SKIP LOCKED, the
"send only the latest due reminder" rule, pushing only after the commit, and re-pushing."""

import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import Engine, text

from paynudge import scheduler
from paynudge.config import Settings
from paynudge.invoice_status import InvoiceStatus
from paynudge.reminder_enums import ReminderKind, ReminderStatus
from paynudge.scheduler import run_once
from support import (
    TODAY,
    Headers,
    act,
    new_invoice,
    reminder_statuses,
    reminders,
    sent_invoice,
    stored,
)

NOW = datetime.combine(TODAY, time(10, 0), tzinfo=UTC)  # one hour after today's 09:00 slot


def sent_due(client: TestClient, headers: Headers, days: int) -> dict[str, Any]:
    """A sent invoice due ``days`` from today (negative: in the past)."""
    due = TODAY + timedelta(days=days)
    issue = min(TODAY, due) - timedelta(days=1)
    return sent_invoice(client, headers, issue_date=str(issue), due_date=str(due))


def reminder_id(engine: Engine, invoice: dict[str, Any], kind: ReminderKind) -> uuid.UUID:
    return reminders(engine, invoice["id"])[kind].id


def queue(redis_client: Redis, settings: Settings) -> list[str]:
    return redis_client.lrange(settings.reminder_queue, 0, -1)


def sql(engine: Engine, statement: str, **params: Any) -> None:
    with engine.begin() as connection:
        connection.execute(text(statement), params)


# --- sent -> overdue (FR-05) ----------------------------------------------------------------


def test_sent_invoices_past_their_due_date_become_overdue(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    yesterday = sent_due(client, alice, -1)
    today = sent_due(client, alice, 0)
    draft = new_invoice(
        client,
        alice,
        issue_date=str(TODAY - timedelta(days=9)),
        due_date=str(TODAY - timedelta(days=2)),
    )
    paid = sent_due(client, alice, -5)
    assert act(client, alice, paid, "mark-paid").status_code == 200

    result = run_once(engine, redis_client, settings, NOW)

    assert result.overdue == 1
    assert stored(engine, yesterday["id"]).status == InvoiceStatus.OVERDUE
    assert stored(engine, today["id"]).status == InvoiceStatus.SENT  # due today is not late
    assert stored(engine, draft["id"]).status == InvoiceStatus.DRAFT
    assert stored(engine, paid["id"]).status == InvoiceStatus.PAID
    assert run_once(engine, redis_client, settings, NOW).overdue == 0  # nothing left to do


# --- queueing (FR-08) -----------------------------------------------------------------------


def test_a_due_reminder_is_queued_and_its_id_pushed(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, 3)  # before_3d is today at 09:00

    result = run_once(engine, redis_client, settings, NOW)

    before = reminders(engine, invoice["id"])[ReminderKind.BEFORE_3D]
    assert result.queued == [before.id]
    assert before.status == ReminderStatus.QUEUED
    assert before.queued_at == NOW
    assert queue(redis_client, settings) == [str(before.id)]
    assert reminder_statuses(engine, invoice["id"]) == {
        ReminderKind.BEFORE_3D: ReminderStatus.QUEUED,
        ReminderKind.DUE: ReminderStatus.PENDING,
        ReminderKind.AFTER_3D: ReminderStatus.PENDING,
        ReminderKind.AFTER_7D: ReminderStatus.PENDING,
    }


def test_reminders_in_the_future_are_left_alone(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, 14)
    before_slot = datetime.combine(TODAY + timedelta(days=11), time(8, 59), tzinfo=UTC)

    assert run_once(engine, redis_client, settings, before_slot).to_push == []
    assert set(reminder_statuses(engine, invoice["id"]).values()) == {ReminderStatus.PENDING}
    assert queue(redis_client, settings) == []


def test_running_twice_does_not_push_the_same_reminder_twice(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    sent_due(client, alice, 3)
    run_once(engine, redis_client, settings, NOW)
    assert run_once(engine, redis_client, settings, NOW + timedelta(minutes=15)).to_push == []
    assert len(queue(redis_client, settings)) == 1


# --- "send only the latest due reminder" (ADR 0010) -----------------------------------------


def test_an_invoice_sent_late_gets_only_its_latest_due_reminder(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, -10)  # all four reminder times are in the past

    result = run_once(engine, redis_client, settings, NOW)

    latest = reminder_id(engine, invoice, ReminderKind.AFTER_7D)
    assert result.queued == [latest]
    assert result.superseded == 3
    assert queue(redis_client, settings) == [str(latest)]
    assert reminder_statuses(engine, invoice["id"]) == {
        ReminderKind.BEFORE_3D: ReminderStatus.CANCELLED,
        ReminderKind.DUE: ReminderStatus.CANCELLED,
        ReminderKind.AFTER_3D: ReminderStatus.CANCELLED,
        ReminderKind.AFTER_7D: ReminderStatus.QUEUED,
    }


def test_a_queued_reminder_is_superseded_when_a_later_one_falls_due(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    """E.g. the worker was down for days: the client gets the current reminder, not both."""
    invoice = sent_due(client, alice, -3)  # due 3 days ago; after_3d is today at 09:00
    run_once(engine, redis_client, settings, NOW - timedelta(days=3))
    assert reminder_statuses(engine, invoice["id"])[ReminderKind.DUE] == ReminderStatus.QUEUED

    result = run_once(engine, redis_client, settings, NOW)

    assert result.superseded == 1
    assert result.queued == [reminder_id(engine, invoice, ReminderKind.AFTER_3D)]
    assert reminder_statuses(engine, invoice["id"]) == {
        ReminderKind.BEFORE_3D: ReminderStatus.CANCELLED,  # superseded in the first run
        ReminderKind.DUE: ReminderStatus.CANCELLED,  # its message is still in Redis: skipped
        ReminderKind.AFTER_3D: ReminderStatus.QUEUED,
        ReminderKind.AFTER_7D: ReminderStatus.PENDING,
    }


def test_reminders_of_different_invoices_do_not_supersede_each_other(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    first = sent_due(client, alice, 0)  # its due reminder is today
    second = sent_due(client, alice, -3)  # its after_3d reminder is today

    result = run_once(engine, redis_client, settings, NOW)

    assert set(result.queued) == {
        reminder_id(engine, first, ReminderKind.DUE),
        reminder_id(engine, second, ReminderKind.AFTER_3D),
    }


def test_a_sent_reminder_does_not_stop_a_later_one(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, 0)
    sql(
        engine,
        "UPDATE reminders SET status = 'sent', sent_at = now() "
        "WHERE invoice_id = :i AND kind = 'before_3d'",
        i=invoice["id"],
    )
    result = run_once(engine, redis_client, settings, NOW)
    assert result.queued == [reminder_id(engine, invoice, ReminderKind.DUE)]
    assert result.superseded == 0


# --- safety nets ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE invoices SET status = 'paid', paid_at = now() WHERE id = :i",
        "UPDATE invoices SET paused = true WHERE id = :i",
    ],
    ids=["paid", "paused"],
)
def test_a_due_reminder_of_a_paid_or_paused_invoice_is_cancelled_not_queued(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    change: str,
) -> None:
    """Mark-paid and pause already cancel reminders; this checks the scheduler does too."""
    invoice = sent_due(client, alice, 3)
    sql(engine, change, i=invoice["id"])  # bypasses the API, so the reminder is still pending

    result = run_once(engine, redis_client, settings, NOW)

    assert result.closed == 1
    assert result.to_push == []
    assert reminder_statuses(engine, invoice["id"])[ReminderKind.BEFORE_3D] == (
        ReminderStatus.CANCELLED
    )


def test_a_reminder_waiting_for_its_retry_is_not_queued_early(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, 3)
    sql(
        engine,
        "UPDATE reminders SET attempts = 1, next_attempt_at = :t "
        "WHERE invoice_id = :i AND kind = 'before_3d'",
        i=invoice["id"],
        t=NOW + timedelta(minutes=10),
    )

    assert run_once(engine, redis_client, settings, NOW).to_push == []
    later = run_once(engine, redis_client, settings, NOW + timedelta(minutes=11))
    assert later.queued == [reminder_id(engine, invoice, ReminderKind.BEFORE_3D)]
    assert reminders(engine, invoice["id"])[ReminderKind.BEFORE_3D].next_attempt_at is None


# --- lost messages --------------------------------------------------------------------------


def test_a_queued_reminder_is_pushed_again_only_after_requeue_after_seconds(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, 3)
    run_once(engine, redis_client, settings, NOW)
    redis_client.delete(settings.reminder_queue)  # the message is lost
    the_id = reminder_id(engine, invoice, ReminderKind.BEFORE_3D)

    assert run_once(engine, redis_client, settings, NOW + timedelta(minutes=29)).to_push == []
    result = run_once(engine, redis_client, settings, NOW + timedelta(minutes=30))

    assert result.requeued == [the_id]
    assert queue(redis_client, settings) == [str(the_id)]
    assert reminders(engine, invoice["id"])[ReminderKind.BEFORE_3D].status == (
        ReminderStatus.QUEUED
    )


class BrokenRedis:
    def rpush(self, *_args: object) -> int:
        raise RedisConnectionError("Redis is down")


def test_a_failed_push_is_retried_by_the_next_run(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, 3)
    the_id = reminder_id(engine, invoice, ReminderKind.BEFORE_3D)

    with pytest.raises(RedisConnectionError):
        run_once(engine, BrokenRedis(), settings, NOW)  # type: ignore[arg-type]

    row = reminders(engine, invoice["id"])[ReminderKind.BEFORE_3D]
    assert row.status == ReminderStatus.QUEUED  # committed before the push
    assert row.queued_at is None  # so the next run pushes it without waiting 30 minutes
    assert run_once(engine, redis_client, settings, NOW + timedelta(seconds=30)).requeued == [
        the_id
    ]


# --- FOR UPDATE SKIP LOCKED -----------------------------------------------------------------


@pytest.fixture
def row_lock(engine: Engine) -> Iterator[Any]:
    """Hold ``SELECT ... FOR UPDATE`` on one reminder in another transaction, like a worker."""
    connection = engine.connect()
    transaction = connection.begin()

    def lock(reminder: uuid.UUID) -> None:
        connection.execute(
            text("SELECT 1 FROM reminders WHERE id = :i FOR UPDATE"), {"i": reminder}
        )

    yield lock
    transaction.rollback()
    connection.close()


def test_a_locked_reminder_is_skipped_not_waited_for(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    row_lock: Any,
) -> None:
    locked = sent_due(client, alice, 3)
    free = sent_due(client, alice, 0)
    row_lock(reminder_id(engine, locked, ReminderKind.BEFORE_3D))
    results: list[scheduler.RunResult] = []

    runner = threading.Thread(
        target=lambda: results.append(run_once(engine, redis_client, settings, NOW))
    )
    runner.start()
    runner.join(timeout=15)

    assert not runner.is_alive(), "the scheduler waited for a locked row"
    assert results[0].queued == [reminder_id(engine, free, ReminderKind.DUE)]
    assert reminder_statuses(engine, locked["id"])[ReminderKind.BEFORE_3D] == (
        ReminderStatus.PENDING
    )


def test_two_schedulers_at_once_queue_every_reminder_exactly_once(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoices = [sent_due(client, alice, days) for days in (3, 3, 0, 0, -3, -3, -7, -10)]
    start = threading.Barrier(2)
    results: list[scheduler.RunResult] = []

    def run() -> None:
        start.wait()
        results.append(run_once(engine, redis_client, settings, NOW))

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    queued = [reminder for result in results for reminder in result.queued]
    assert len(queued) == len(set(queued)) == len(invoices)
    assert sorted(queue(redis_client, settings)) == sorted(str(r) for r in queued)


def test_one_run_queues_at_most_the_batch_size(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    for _ in range(3):
        sent_due(client, alice, 3)
    small = settings.model_copy(update={"scheduler_batch_size": 2})
    assert len(run_once(engine, redis_client, small, NOW).queued) == 2
    assert len(run_once(engine, redis_client, small, NOW).queued) == 1


# --- the process: --once, the loop and its heartbeat ----------------------------------------


def test_main_once_runs_one_pass_and_exits(
    client: TestClient, alice: Headers, engine: Engine, redis_client: Redis, settings: Settings
) -> None:
    invoice = sent_due(client, alice, -1)
    assert scheduler.main(["--once"]) == 0
    the_id = reminder_id(engine, invoice, ReminderKind.DUE)
    assert queue(redis_client, settings) == [str(the_id)]
    assert stored(engine, invoice["id"]).status == InvoiceStatus.OVERDUE


def test_main_runs_until_stopped(
    monkeypatch: pytest.MonkeyPatch, redis_client: Redis, engine: Engine
) -> None:
    stopped = threading.Event()
    stopped.set()  # as if SIGTERM arrived at once
    monkeypatch.setattr(scheduler, "stop_event_on_signals", lambda: stopped)
    assert scheduler.main([]) == 0


def test_the_loop_runs_repeatedly_and_beats_until_stopped(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    tmp_path: Path,
) -> None:
    sent_due(client, alice, 3)
    heartbeat = tmp_path / "heartbeat"
    fast = settings.model_copy(
        update={"scheduler_interval_seconds": 1, "heartbeat_file": str(heartbeat)}
    )
    stop = threading.Event()
    loop = threading.Thread(
        target=scheduler.run_forever, args=(engine, redis_client, fast, stop, lambda: NOW)
    )
    loop.start()
    try:
        for _ in range(100):
            if queue(redis_client, settings) and heartbeat.exists():
                break
            stop.wait(0.1)
    finally:
        stop.set()
        loop.join(timeout=10)
    assert not loop.is_alive()
    assert len(queue(redis_client, settings)) == 1
    assert heartbeat.exists()


def test_a_failing_run_is_retried_and_gives_no_heartbeat(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
    alice: Headers,
    engine: Engine,
    settings: Settings,
    tmp_path: Path,
) -> None:
    sent_due(client, alice, 3)
    heartbeat = tmp_path / "heartbeat"
    broken = settings.model_copy(update={"heartbeat_file": str(heartbeat)})
    monkeypatch.setattr(scheduler, "RETRY_AFTER_FAILURE_SECONDS", 0.05)
    attempts: list[datetime] = []
    stop = threading.Event()

    def clock() -> datetime:
        attempts.append(NOW)
        if len(attempts) >= 3:
            stop.set()
        return NOW

    scheduler.run_forever(engine, BrokenRedis(), broken, stop, clock)  # type: ignore[arg-type]

    assert len(attempts) == 3  # it kept trying
    assert not heartbeat.exists()  # and never reported itself healthy
