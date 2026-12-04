# 0009. Reminder rows: created once, cancelled on pay or pause, restored only for the future

- Status: Accepted
- Date: 2026-12-04

## Context
US-06 / FR-07: sending an invoice creates one reminder per offset (−3, 0, +3, +7 days from the
due date). FR-09: each reminder is sent at most once. FR-10: paying or pausing an invoice sets
its pending reminders to `cancelled`. The specification gives no time of day, says nothing
about reminders that are already queued when the invoice is paid, and nothing about resuming.
The worker and scheduler arrive in PR 6; this ADR covers the rows they will work on.

## Decisions

**1. Created exactly once.** `reminders` has `UNIQUE (invoice_id, kind)` and the four rows
are inserted with `INSERT ... ON CONFLICT (invoice_id, kind) DO NOTHING`. Whatever the
application does, the database cannot hold a second reminder of the same kind for an invoice
(tested with a plain SQL `INSERT`). Together with the row lock on the invoice, a second Send
returns 409 and still leaves exactly four rows.

**2. Time of day.** Every reminder is scheduled at **09:00 UTC** on its day. All dates are UTC.

**3. Every action locks the invoice row** (`SELECT ... FOR UPDATE`) before reading its status.
Two Send clicks at the same moment produce one email and one 409 (tested with two threads).

**4. Cancelling covers `pending` and `queued`.** A reminder that the scheduler has already
pushed to Redis is cancelled too. The worker (PR 6) locks the reminder row and sends only while
it is still `queued`, so a cancelled one is skipped. `sent` and `failed` rows are history and
are never changed.

**5. Pause and resume.** Pausing sets `paused = true` and cancels as in 4. Resuming sets
`paused = false` and puts back to `pending` only the cancelled reminders whose time is still
in the future. Reminders missed while paused stay cancelled, so a resume never sends a burst
of late reminders. Pausing or resuming twice changes nothing; a draft or paid invoice cannot
be paused or resumed (409).

**6. Public token.** `secrets.token_urlsafe(32)`: 256 random bits, 43 URL-safe characters,
unique in the database, created at Send and never changed. The public view returns no ids and
no email addresses, and is served with `Cache-Control: no-store`,
`Referrer-Policy: no-referrer` and `X-Robots-Tag: noindex`. The request log records only the
route template, never the token (checked in the evidence).

## Consequences
- The scheduler query (PR 6) is `status = 'pending' AND scheduled_for <= now()`, served by the
  `(status, scheduled_for)` index.
- An invoice sent after its due date gets reminders that are already due. Which one is sent is
  decided in PR 6 (the "send only the latest due reminder" ADR the owner asked for):
  see [ADR 0010](0010-reminder-worker-and-latest-due-rule.md).
