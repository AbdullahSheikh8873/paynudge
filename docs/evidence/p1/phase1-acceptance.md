# Phase 1 acceptance — user stories and criteria, with the proof

Checked on 2026-12-06 against branch `feat/p1-e2e-and-evidence` (PR 9), on top of `main` with
PRs 1 to 8 merged. "Pass" means checked in this PR, against the repository and the running stack.
Files named below are in `docs/evidence/p1/` unless a path is given. The owner's screenshots
were added on 2026-12-07 (see "Screenshots"); the other evidence from the spec, the `docker images`
output and the test report, is in `image-sizes.txt` and `pr9-make-test-lint.txt`.

## Acceptance criteria (spec Section 6, Phase 1)

| ID | Criterion | Result | Proof |
|---|---|---|---|
| P1-AC-01 | `make up` on a clean clone brings the whole stack up; the README steps are sufficient | **Pass** | `pr9-clean-clone.txt`: fresh `git clone`, no `.env`, `make up` (the README's first step) creates `.env`, builds and waits until healthy in 78 s; `make ps` shows every service healthy and `migrations` "Exited (0)"; the README URLs answer 200; `make e2e` passes on that clone. Build steps were cached on this machine (see the note in the file). |
| P1-AC-02 | An invoice with a past due date plus one scheduler run gives exactly **one** email in Mailpit | **Pass** | `e2e-smoke.txt` step 08: invoice due 10 days ago, sent (1 invoice email), `paynudge.scheduler --once` → exactly 1 reminder email (2 in total), 1 reminder sent and 3 cancelled by the latest-only rule (ADR 0010); step 09: a second run sends nothing. The same run with the worker stopped fails at step 08, so the check can fail. Earlier: `pr6-worker-scheduler-checks.txt`. |
| P1-AC-03 | The same reminder id pushed twice still gives exactly one email (automated test) | **Pass** (PR 6) | `apps/api/tests/test_worker.py`: `test_the_same_id_pushed_twice_sends_exactly_one_email` and `test_p1_ac_03_duplicate_messages_give_one_email_in_mailpit` (real Mailpit); run in `pr9-make-test-lint.txt`. |
| P1-AC-04 | `docker inspect` shows every application container running as a non-root user | **Pass** | `pr9-container-users.txt`: api, worker, scheduler, web and migrations `User=10001:10001`, Mailpit `65534`; `docker top` shows the processes really run under those ids; the seed container uses the same api image (`10001:10001`). Postgres and Redis (official images) run their servers as uid 70 and 999. The test-only images (`api-test`, `e2e`, `web-check`) run as root; they are never deployed. |
| P1-AC-05 | Every image under 300 MB; sizes in `docs/evidence/p1/image-sizes.txt` | **Pass, on the unpacked size** | `image-sizes.txt`: unpacked api 258.4 MB, worker 258.3 MB, web 260.7 MB; compressed 85.9 to 87.3 MB. **Read the caveat in the file:** `docker image ls` on this machine (containerd image store) shows a DISK USAGE column of 346 to 347 MB, which adds the compressed copy to the unpacked files. The claim uses the unpacked size, the classic image size. |
| P1-AC-06 | `make test` passes with at least 70% line coverage on `apps/api` | **Pass** | `pr9-make-test-lint.txt`: 288 passed, coverage 99.78% (gate `--cov-fail-under=70`); web: 74 passed. |
| P1-AC-07 | User A requesting user B's invoice by id gets 404 (test) | **Pass** (PR 4) | `apps/api/tests/test_invoices.py::test_p1_ac_07_other_users_invoice_is_404`, plus `test_invoice_actions.py::test_another_users_invoice_is_404_and_unchanged`; live: `e2e-smoke.txt` step 07 and `pr8-web-invoices-checks.txt` section 6 (through the web). |
| P1-AC-08 | `gitleaks detect` reports no findings | **Pass** | `pr9-gitleaks-and-grep.txt`: `gitleaks detect --redact` "no leaks found" over every commit of this branch, and the two `git grep` checks print nothing. |

The two `git grep` checks (12-digit numbers such as AWS account IDs and personal email addresses;
JWTs) are written here with split quotes. The shell joins `"ey""J"` into the same search text, so
the commands are identical to the owner's, but this file does not match itself:

```bash
git grep -n -I -E "\b[0-9]{12}\b|gm""ail"
git grep -n -I "ey""J"
```

## Screenshots (spec "Evidence to capture")

Taken by the owner on 2026-12-07 from the local stack, with fake data only, in
`docs/evidence/p1/screenshots/`.

| Screenshot | What it shows | Supports |
|---|---|---|
| [`dashboard.png`](screenshots/dashboard.png) | The dashboard after login: 31.30 EUR outstanding on 1 invoice, 0 overdue invoices, 0 reminders sent | US-08 |
| [`public-invoice.png`](screenshots/public-invoice.png) | The client's public invoice page, no login and no navigation: INV-2026-0002 from Erin Studio to Dave Client, two line items, total 31.30 EUR, due 20 Dec 2026 | US-04, US-05 |
| [`mailpit-inbox.png`](screenshots/mailpit-inbox.png) | Mailpit with exactly one message: "Invoice INV-2026-0002 from Erin Studio" to `dave@example.com`, with the link to the public page (cut off before the token) | US-04 |

## User stories (spec Section 3.2)

| ID | Story | Priority | Result | Proof |
|---|---|---|---|---|
| US-01 | Register and log in with email and password | MUST | **Done** | API PR 2 (`test_auth.py`), web PR 7 (login and register pages); `e2e-smoke.txt` step 02. Rate limits per browser fixed in PR 9: `pr9-rate-limit-checks.txt`, ADR 0013. |
| US-02 | Add, edit and archive clients | MUST | **Done** | API PR 3 (`test_clients.py`), web PR 7 (client list, form, edit, archive; `pr7-web-checks.txt`); `e2e-smoke.txt` step 03 (add only). |
| US-03 | Create an invoice with line items, currency and a due date | MUST | **Done** | API PR 4 (`test_invoices.py`), web PR 8 (`pr8-web-invoices-checks.txt`); `e2e-smoke.txt` step 04. A draft can be edited through the API (`PATCH`), not yet on a web page (see "Not done"). |
| US-04 | Send an invoice; the client gets an email with a public link | MUST | **Done** | API PR 5 (`test_invoice_actions.py`), web PR 8; `e2e-smoke.txt` step 05 (exactly 1 email, with the link). |
| US-05 | The client opens the link without an account | MUST | **Done** | API PR 5 (`test_public.py`), web PR 8 (`/i/<token>`, `pr8-web-invoices-checks.txt` sections 2 and 3); `e2e-smoke.txt` step 06 (API and web, unknown token 404). |
| US-06 | Reminders at −3, 0, +3 and +7 days | MUST | **Done** | Reminder rows PR 5 (`test_reminders.py`), scheduler and worker PR 6 (`test_scheduler.py`, `test_worker.py`); `e2e-smoke.txt` steps 08 and 09. The e2e covers the overdue case; each offset is covered by the unit tests. |
| US-07 | Mark paid, which cancels pending reminders | MUST | **Done** | API PR 5 (`test_invoice_actions.py`), web PR 8; `e2e-smoke.txt` step 11 (no reminder left pending or queued). |
| US-08 | Dashboard: outstanding total, overdue count, reminders sent | SHOULD | **Done** | API PR 6 (`test_dashboard.py`), web PR 8; `e2e-smoke.txt` steps 10 and 12 (15630 EUR, 1 overdue, 1 sent; then nothing outstanding). |
| US-09 | Pause reminders for one invoice | SHOULD | **Done** | API PR 5 (`test_invoice_actions.py`), web PR 8 (Pause and Resume buttons, `pr8-web-invoices-checks.txt` section 9). Not part of the e2e. |
| US-10 | Friendly or firm reminder tone | STRETCH | **Not done** | Stretch goal, not started. |

## Phase 1 tasks (spec Section 6) at a glance

| Task | Result | Where |
|---|---|---|
| 1. API, FR-01 to FR-07 and FR-12 to FR-15, models, migrations, seed | Done | `apps/api`, PRs 1 to 5; `make seed` |
| 2. Worker and scheduler, Section 3.7 idempotency | Done | PR 6, ADR 0010 |
| 3. Web pages | Done, except a page to edit a draft | PRs 7 and 8 |
| 4. Email adapter, SMTP and SES by `EMAIL_BACKEND` | Done | PR 5, ADR 0008; SES is tested with a stubbed AWS client only (`test_mailer.py`), real SES comes with Phase 3/4 |
| 5. JSON logs without passwords, tokens or email bodies | Done | `test_logging.py`, `test_auth.py`, `pr8-web-invoices-checks.txt` section 7 |
| 6. Multi-stage Dockerfiles, pinned digests, non-root, `.dockerignore` | Done | `apps/*/Dockerfile`, `docs/versions.md`, `pr9-container-users.txt` |
| 7. Compose with health checks and `service_healthy` | Done | `deploy/local/docker-compose.yml`, `pr9-clean-clone.txt` |
| 8. Unit tests and one end-to-end script | Done | `apps/api/tests`, `apps/api/tests/e2e/smoke.py`, `e2e-smoke.txt` |
| 9. Makefile `up`, `down`, `logs`, `test`, `lint`, `seed`, `e2e` | Done | `Makefile` (`e2e` added in PR 9) |

## Not done, or done differently (honest list)

- **Image size wording** (P1-AC-05): under 300 MB unpacked, but `docker image ls` on this machine
  shows 346 to 347 MB in its DISK USAGE column. An examiner who reads only that column sees a
  failure; `image-sizes.txt` explains the difference.
- **The e2e does not click through the web forms.** It drives the API and opens the web app's
  public page; the forms are Server Actions and need a browser. The forms were checked by hand in
  the PR 7 and PR 8 browser walkthroughs, and the login form is posted for real in
  `pr9-rate-limit-checks.txt`.
- **No page to edit a draft invoice.** The API supports it (`PATCH /v1/invoices/{id}`); the page
  was optional for PR 8 and PR 9.
- **US-10** (stretch) is not done.
- **NFR-01 timing** (usable within 2 minutes): 78 s with the build cache warm. A machine that has
  never built PayNudge also downloads base images and dependencies, which was not timed.
- **`make scan`** is listed in `CLAUDE.md` but is not in the Makefile yet; Gitleaks runs through
  pre-commit and by hand, and Trivy and Hadolint arrive with Phase 2 (DevSecOps).
- **Data model differences** from spec Section 3.5, both documented: `reminders.queued_at` and
  `next_attempt_at` (ADR 0010).
- **Local address spoofing**: on a developer machine a browser can claim any address on login,
  because nothing sits in front of the web server; production needs Caddy to overwrite the header
  and a matching `TRUSTED_PROXY_IPS` (ADR 0013, Phase 4).
- Not run in Phase 1, as planned: `terraform validate` (no Terraform yet), Hadolint and Trivy
  (Phase 2).
