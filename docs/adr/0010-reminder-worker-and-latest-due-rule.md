# 0010. Reminder worker and scheduler: send only the latest due reminder

- Status: Accepted
- Date: 2026-12-04

## Context
Spec Section 3.7 describes the flow: a scheduler queues due `pending` reminders on a Redis list
at least every 15 minutes (FR-08), a worker sends them, a duplicate queue message must never send
a second email (FR-09), and a failed send is retried up to 5 times (FR-11). Two things are not
settled by the specification:

- **Several reminders of one invoice can be due at the same time.** An invoice sent after its due
  date already has two to four reminders in the past (ADR 0009), and so does any invoice after a
  scheduler or worker outage. Sending all of them would give the client a burst of emails, and
  P1-AC-02 ("exactly one email") could not hold.
- **How a retry waits.** "Re-queue" taken literally retries at once, so a mail outage of a few
  seconds would use up all 5 attempts.

## Options considered (several reminders due at once)
1. **Send every due reminder.** Simple, but the client gets up to four emails in a minute, which
   is exactly what the product promises not to do.
2. **Send the earliest and drop the later ones.** The client gets "due in 3 days" about an invoice
   that is already a week late.
3. **Send only the latest due reminder and cancel the older due ones.** The client gets one email
   that matches the real situation.

## Decision
**1. Latest due only (option 3).** A due, unsent (`pending` or `queued`) reminder is *superseded*
when the same invoice has another reminder with a later `scheduled_for` that is also due. The
scheduler sets superseded reminders to `cancelled` and queues only the latest one. This includes
an older reminder that is already `queued`: its message may still be in Redis, but the worker
sends only `queued` rows, so it is skipped. The rule looks at every reminder of the invoice, not
only at the rows locked in one run, so a batch limit cannot change the result. The email text is
chosen from the actual date when it is sent ("is due on", "is due today", "was due on … and is
still open") and always states the due date, so a late or retried reminder is still true.

**2. Scheduler.** Each run (every 15 minutes, or once with `--once`):
- marks `sent` invoices whose due date has passed as `overdue`, through the FR-05 status machine;
- locks due reminders with `SELECT … FOR UPDATE SKIP LOCKED`, so a second scheduler, or a worker
  holding a row, is skipped instead of waited for, and no row is queued twice;
- sets the chosen rows to `queued` with `queued_at`, **commits, and only then** pushes the ids
  with `RPUSH`, so a worker can never pop an id whose row is not committed as `queued` yet;
- pushes again a `queued` row whose `queued_at` is older than 30 minutes (a lost message). If the
  push itself fails, `queued_at` is cleared so the next run pushes at once.

The approved plan said `LPUSH`. With `BLPOP` on the same end that makes the list a stack (newest
first), so the scheduler uses `RPUSH` and the list is first in, first out. The check
`redis-cli LPUSH paynudge:reminders <id>` still works for adding a duplicate by hand.

**3. Worker.** For each id from `BLPOP`, in one transaction: `SELECT … FOR UPDATE` on the
reminder row (blocking, so a second worker with the same id waits and then sees `sent`); return if
the row is not `queued`; cancel without sending if the invoice is paid, paused or closed; else
send, set `sent`, commit. The invoice row is read but **not** locked: the API locks the invoice
first and the reminders second, so locking in the other order here could deadlock with
mark-paid.

**4. Retries.** Every send attempt increments `attempts`. On failure the error *type* is stored in
`last_error` (never an address or text), the row goes back to `pending` with `next_attempt_at`
5, 10, 20 and 40 minutes later, and the first scheduler run after that time queues it again. The
5th failure sets `failed`, so a mail outage has to last more than about an hour and a half before
a reminder is given up.

**5. Two columns beyond spec Section 3.5.** `reminders.queued_at` and `reminders.next_attempt_at`
(migration 0006), needed for points 2 and 4.

**6. One image, two commands.** `apps/worker/Dockerfile` packages the same `paynudge` package as
the API (named build context `api`), without the migrations: `python -m paynudge.worker` (default)
and `python -m paynudge.scheduler`. Neither has a port; the health check is a heartbeat file in
`/tmp` that each loop touches only while its database and Redis work. SIGTERM finishes the
reminder in hand before the process exits.

## Consequences
- A duplicate queue message can never cause a second email (tested with the same id twice, with
  two workers at once, and end to end through Mailpit).
- **Honest limit:** the email is sent inside the transaction. If the process dies after the mail
  service accepted the email but before the commit, the row is still `queued` and that one
  reminder can be sent again after 30 minutes. SMTP and SES `SendEmail` have no idempotency key,
  so this window cannot be closed completely; it is kept as short as one network call.
- `cancelled` now has two causes: paid or paused (ADR 0009), and superseded. A separate status
  would need an enum migration and is not worth it for this project; the scheduler logs how many
  it superseded in each run.
- Rare edge: if a worker is sending an older reminder at the very moment a later one becomes due,
  the scheduler skips the locked row and both can be sent, minutes apart.
- Reminders go out up to 15 minutes after their 09:00 UTC slot.
- Production alternative: Amazon SQS with a visibility timeout and a dead-letter queue instead
  of the Redis list and the 30-minute re-push (spec Section 2.4).
