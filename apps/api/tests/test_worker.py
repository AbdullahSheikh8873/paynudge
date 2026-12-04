"""The worker (FR-09, FR-11, P1-AC-03): SELECT ... FOR UPDATE on the reminder row, send only while
it is queued, retries with a growing delay, and ``failed`` after 5 attempts."""

import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import Engine, text

from paynudge import worker
from paynudge.config import Settings
from paynudge.mailer import SmtpSender
from paynudge.reminder_enums import ReminderKind, ReminderStatus
from paynudge.scheduler import run_once
from paynudge.worker import Outcome, handle_message, handle_reminder, retry_delay
from support import TODAY, Headers, RecordingSender, act, new_client, reminders, sent_invoice

NOW = datetime.combine(TODAY, time(10, 0), tzinfo=UTC)


def queued_reminder(
    client: TestClient,
    headers: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    days: int = -1,
    **invoice_fields: Any,
) -> tuple[dict[str, Any], uuid.UUID]:
    """A sent invoice due ``days`` from today, after one scheduler run. Returns the queued id."""
    due = TODAY + timedelta(days=days)
    invoice = sent_invoice(
        client,
        headers,
        issue_date=str(min(TODAY, due) - timedelta(days=1)),
        due_date=str(due),
        **invoice_fields,
    )
    [reminder] = run_once(engine, redis_client, settings, NOW).queued
    return invoice, reminder


def row(engine: Engine, invoice: dict[str, Any], reminder: uuid.UUID) -> Any:
    [found] = [r for r in reminders(engine, invoice["id"]).values() if r.id == reminder]
    return found


@pytest.fixture
def outbox() -> RecordingSender:
    """The worker's sender; separate from ``mailer``, which records the API's invoice emails."""
    return RecordingSender()


@pytest.fixture
def loop_settings(settings: Settings, tmp_path: Path) -> Settings:
    return settings.model_copy(
        update={"worker_poll_seconds": 1, "heartbeat_file": str(tmp_path / "heartbeat")}
    )


@pytest.fixture
def run_worker(engine: Engine, redis_client: Redis, loop_settings: Settings) -> Iterator[Any]:
    """Start ``run_forever`` in a thread; it is stopped when the test ends."""
    stop = threading.Event()
    threads: list[threading.Thread] = []

    def start(sender: Any) -> None:
        thread = threading.Thread(
            target=worker.run_forever,
            args=(engine, redis_client, sender, loop_settings, stop, lambda: NOW),
        )
        thread.start()
        threads.append(thread)

    yield start
    stop.set()
    for thread in threads:
        thread.join(timeout=10)
        assert not thread.is_alive()


def wait_until(condition: Any, seconds: float = 10) -> None:
    deadline = datetime.now(UTC) + timedelta(seconds=seconds)
    while not condition():
        assert datetime.now(UTC) < deadline, "timed out"
        threading.Event().wait(0.05)


# --- one reminder ---------------------------------------------------------------------------


def test_a_queued_reminder_is_sent_once_and_marked_sent(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    outbox: RecordingSender,
) -> None:
    client_id = new_client(client, alice, name="Jane Doe", email="jane@acme.example")
    invoice, reminder = queued_reminder(
        client, alice, engine, redis_client, settings, client_id=client_id
    )

    assert handle_reminder(engine, outbox, settings, reminder, NOW) == Outcome.SENT

    [email] = outbox.sent
    assert email.to == "jane@acme.example"
    assert email.reply_to is not None and email.reply_to.endswith("@example.com")
    # Due yesterday, so the "due" reminder goes out a day late and says so.
    assert email.subject == f"Overdue: invoice {invoice['number']} was due on {invoice['due_date']}"
    assert "156.30 EUR" in email.text
    assert email.text.count("http://localhost:3000/i/") == 1
    stored = row(engine, invoice, reminder)
    assert stored.status == ReminderStatus.SENT
    assert stored.sent_at == NOW
    assert stored.attempts == 1
    assert stored.last_error is None


@pytest.mark.parametrize(
    ("days", "kind", "subject_start"),
    [
        (3, ReminderKind.BEFORE_3D, "Reminder: invoice"),
        (0, ReminderKind.DUE, "Invoice"),
        (-3, ReminderKind.AFTER_3D, "Overdue: invoice"),
        (-7, ReminderKind.AFTER_7D, "Overdue: invoice"),
    ],
)
def test_each_kind_has_its_own_wording_and_states_the_due_date(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    outbox: RecordingSender,
    days: int,
    kind: ReminderKind,
    subject_start: str,
) -> None:
    invoice, reminder = queued_reminder(client, alice, engine, redis_client, settings, days)
    assert row(engine, invoice, reminder).kind == kind

    handle_reminder(engine, outbox, settings, reminder, NOW)

    [email] = outbox.sent
    assert email.subject.startswith(subject_start)
    assert invoice["number"] in email.subject
    assert invoice["due_date"] in email.text
    assert "If you have already paid" in email.text


# --- P1-AC-03 / FR-09: a duplicate message never sends a second email -----------------------


def test_the_same_id_pushed_twice_sends_exactly_one_email(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    outbox: RecordingSender,
) -> None:
    invoice, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    redis_client.rpush(settings.reminder_queue, str(reminder))  # the duplicate delivery

    outcomes = []
    while (raw := redis_client.lpop(settings.reminder_queue)) is not None:
        outcomes.append(handle_message(engine, outbox, settings, raw, NOW))

    assert outcomes == [Outcome.SENT, Outcome.DUPLICATE]
    assert len(outbox.sent) == 1
    assert row(engine, invoice, reminder).attempts == 1


def test_two_workers_with_the_same_id_at_the_same_moment_send_one_email(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
) -> None:
    """The second worker blocks on FOR UPDATE until the first commits, then sees ``sent``."""
    _, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    slow = RecordingSender(delay=0.5)  # the first worker is still "sending" when the second starts
    start = threading.Barrier(2)
    outcomes: list[Outcome] = []

    def work() -> None:
        start.wait()
        outcomes.append(handle_reminder(engine, slow, settings, reminder, NOW))

    threads = [threading.Thread(target=work) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)

    assert sorted(outcomes) == sorted([Outcome.SENT, Outcome.DUPLICATE])
    assert len(slow.sent) == 1


def test_p1_ac_03_duplicate_messages_give_one_email_in_mailpit(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    run_worker: Any,
) -> None:
    """End to end through Redis, two worker loops and the real Mailpit container."""
    address = f"ac03-{uuid.uuid4().hex[:12]}@acme.example"
    client_id = new_client(client, alice, email=address)
    _, reminder = queued_reminder(
        client, alice, engine, redis_client, settings, client_id=client_id
    )
    redis_client.rpush(settings.reminder_queue, str(reminder), str(reminder))
    smtp = SmtpSender(settings.smtp_host, settings.smtp_port, settings.email_from, timeout=5)
    run_worker(smtp)
    run_worker(smtp)  # two workers compete for the three messages

    wait_until(lambda: redis_client.llen(settings.reminder_queue) == 0)
    wait_until(
        lambda: row_status(engine, reminder) == ReminderStatus.SENT,
    )
    with httpx.Client(base_url=f"http://{settings.smtp_host}:8025/api/v1", timeout=5) as api:
        found = api.get("/search", params={"query": f'to:"{address}"'}).json()["messages"]
    assert len(found) == 1


def row_status(engine: Engine, reminder: uuid.UUID) -> ReminderStatus:
    with engine.connect() as connection:
        status = connection.execute(
            text("SELECT status FROM reminders WHERE id = :i"), {"i": reminder}
        ).scalar_one()
    return ReminderStatus(status)


# --- reminders that must not be sent -------------------------------------------------------


def test_a_cancelled_reminder_is_not_sent(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    outbox: RecordingSender,
) -> None:
    """Mark-paid after the id was pushed: the message is still in Redis, the row is cancelled."""
    invoice, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    assert act(client, alice, invoice, "mark-paid").status_code == 200

    assert handle_reminder(engine, outbox, settings, reminder, NOW) == Outcome.DUPLICATE
    assert outbox.sent == []
    assert row(engine, invoice, reminder).status == ReminderStatus.CANCELLED


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE invoices SET status = 'paid', paid_at = now() WHERE id = :i",
        "UPDATE invoices SET paused = true WHERE id = :i",
    ],
    ids=["paid", "paused"],
)
def test_a_queued_reminder_of_a_paid_or_paused_invoice_is_cancelled_without_email(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    outbox: RecordingSender,
    change: str,
) -> None:
    invoice, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    with engine.begin() as connection:  # bypasses the API, so the row is still queued
        connection.execute(text(change), {"i": invoice["id"]})

    assert handle_reminder(engine, outbox, settings, reminder, NOW) == Outcome.CANCELLED
    assert outbox.sent == []
    assert row(engine, invoice, reminder).status == ReminderStatus.CANCELLED


def test_a_pending_reminder_is_not_sent_by_a_stale_message(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    outbox: RecordingSender,
) -> None:
    """A row waiting for its retry is ``pending``: an old message for it does nothing."""
    _, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE reminders SET status = 'pending' WHERE id = :i"), {"i": reminder}
        )
    assert handle_reminder(engine, outbox, settings, reminder, NOW) == Outcome.DUPLICATE
    assert outbox.sent == []


def test_unknown_and_malformed_messages_are_ignored(
    engine: Engine, settings: Settings, outbox: RecordingSender
) -> None:
    assert handle_message(engine, outbox, settings, str(uuid.uuid4()), NOW) == Outcome.MISSING
    assert handle_message(engine, outbox, settings, "not-a-uuid", NOW) == Outcome.MISSING
    assert outbox.sent == []


# --- FR-11: retries and failure -------------------------------------------------------------


def test_retry_delay_doubles_and_is_capped_at_a_day() -> None:
    assert [retry_delay(n, 300) for n in (1, 2, 3, 4)] == [
        timedelta(minutes=5),
        timedelta(minutes=10),
        timedelta(minutes=20),
        timedelta(minutes=40),
    ]
    assert retry_delay(30, 300) == timedelta(hours=24)


def test_a_failed_send_goes_back_to_pending_with_a_delay(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
) -> None:
    invoice, reminder = queued_reminder(client, alice, engine, redis_client, settings)

    outcome = handle_reminder(engine, RecordingSender(fail=True), settings, reminder, NOW)

    assert outcome == Outcome.RETRY
    stored = row(engine, invoice, reminder)
    assert stored.status == ReminderStatus.PENDING
    assert stored.attempts == 1
    assert stored.last_error == "SMTPServerDisconnected"  # the error type, never an address
    assert stored.next_attempt_at == NOW + timedelta(minutes=5)
    assert stored.queued_at is None
    assert stored.sent_at is None


def test_five_failed_sends_leave_the_reminder_failed_with_the_error(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
) -> None:
    """FR-11, through the real cycle: worker fails -> pending -> scheduler queues -> ..."""
    invoice, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    failing = RecordingSender(fail=True)
    now = NOW
    outcomes = []
    for _ in range(5):
        outcomes.append(handle_reminder(engine, failing, settings, reminder, now))
        if outcomes[-1] == Outcome.RETRY:
            now = row(engine, invoice, reminder).next_attempt_at
            assert run_once(engine, redis_client, settings, now).queued == [reminder]

    assert outcomes == [Outcome.RETRY] * 4 + [Outcome.FAILED]
    stored = row(engine, invoice, reminder)
    assert stored.status == ReminderStatus.FAILED
    assert stored.attempts == 5
    assert stored.last_error == "SMTPServerDisconnected"
    assert run_once(engine, redis_client, settings, now + timedelta(days=1)).to_push == []


class ExplodingSender:
    def send(self, _email: object) -> None:
        raise RuntimeError("unexpected")


def test_an_unexpected_sender_error_also_counts_as_an_attempt(
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
) -> None:
    invoice, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    assert handle_reminder(engine, ExplodingSender(), settings, reminder, NOW) == Outcome.RETRY
    assert row(engine, invoice, reminder).last_error == "RuntimeError"


# --- the loop -------------------------------------------------------------------------------


def test_the_loop_survives_a_bad_message_and_beats(
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
    alice: Headers,
    engine: Engine,
    redis_client: Redis,
    settings: Settings,
    loop_settings: Settings,
    outbox: RecordingSender,
    run_worker: Any,
) -> None:
    _, reminder = queued_reminder(client, alice, engine, redis_client, settings)
    real = worker.handle_message
    calls: list[str] = []

    def first_call_explodes(*args: Any) -> Outcome:
        calls.append(args[3])
        if len(calls) == 1:
            raise RuntimeError("database went away")
        return real(*args)

    monkeypatch.setattr(worker, "handle_message", first_call_explodes)
    redis_client.lpush(settings.reminder_queue, "boom")  # before the real id
    run_worker(outbox)

    wait_until(lambda: len(outbox.sent) == 1)
    assert calls == ["boom", str(reminder)]
    assert Path(loop_settings.heartbeat_file).exists()


class DownRedis:
    def blpop(self, *_args: object, **_kwargs: object) -> None:
        raise RedisConnectionError("Redis is down")


def test_the_loop_gives_no_heartbeat_while_redis_is_down(
    engine: Engine, loop_settings: Settings, outbox: RecordingSender
) -> None:
    stop = threading.Event()
    loop = threading.Thread(
        target=worker.run_forever,
        args=(engine, DownRedis(), outbox, loop_settings, stop),
    )
    loop.start()
    stop.wait(0.3)
    stop.set()
    loop.join(timeout=10)
    assert not loop.is_alive()
    assert not Path(loop_settings.heartbeat_file).exists()


def test_main_starts_and_stops_cleanly(monkeypatch: pytest.MonkeyPatch, engine: Engine) -> None:
    stopped = threading.Event()
    stopped.set()  # as if SIGTERM arrived at once
    monkeypatch.setattr(worker, "stop_event_on_signals", lambda: stopped)
    assert worker.main() == 0
