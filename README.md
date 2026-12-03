# PayNudge

A small invoicing web application that reminds clients automatically until an invoice is paid,
built to demonstrate production DevOps practice on AWS.

> **Status:** Phase 1 — application and containers, in progress. Nothing is deployed yet.

## Quick start (local)

Requirements: WSL Ubuntu with Docker and GNU Make (see [ADR 0001](docs/adr/0001-local-toolchain-in-wsl.md)).
No Python or Node.js is needed on the host to run the stack or the tests.

```bash
make up      # create deploy/local/.env with random passwords, build, start, wait until healthy
make seed    # demo user demo@example.com (password: DEMO_PASSWORD in deploy/local/.env)
make ps      # every service; `migrations` shows "Exited (0)" once the schema is up to date
make test    # pytest with coverage against real PostgreSQL and Redis containers
make lint    # ruff
make logs    # follow JSON logs from every service
make down    # stop everything (the database volume is kept)
```

| URL | What |
|---|---|
| <http://localhost:8000/healthz> | Liveness: the API process is up |
| <http://localhost:8000/readyz> | Readiness: PostgreSQL and Redis are reachable (503 if not) |
| <http://localhost:8000/docs> | Interactive API documentation (register, log in, then **Authorize** with the access token) |
| <http://localhost:8025> | Mailpit: every email the local stack sends lands here; nothing leaves your machine |

Authentication: `POST /v1/auth/register`, `/login` and `/refresh`. Passwords are hashed with
Argon2id; access tokens last 15 minutes and refresh tokens 7 days. Refresh tokens cannot be
revoked early — see [ADR 0006](docs/adr/0006-stateless-refresh-tokens.md).

Clients: `GET POST /v1/clients`, `GET PATCH DELETE /v1/clients/{id}`. `DELETE` archives the
client (it is hidden from the list unless `?include_archived=true`); clients are never deleted.
Every query is scoped to the logged-in user: another user's id returns **404**, exactly like an
id that does not exist.

Invoices: `GET POST /v1/invoices` (filter with `?status=draft|sent|paid|overdue`),
`GET PATCH /v1/invoices/{id}` (only a draft can be edited). Money is stored as integer minor
units plus an ISO 4217 code, never as floating point: send `unit_price_cents` as a JSON integer
(`1210` = 12.10 EUR) and `quantity` as a string (`"1.5"`). The server computes every line amount
(rounded half-up) and the total (sum of the lines). Numbers run per user and per year:
`INV-2026-0001`, `INV-2026-0002`, … See [ADR 0007](docs/adr/0007-money-and-invoice-numbers.md).

Sending and reminders: `POST /v1/invoices/{id}/send` emails the client a private link and
schedules four reminders (3 days before the due date, on it, 3 and 7 days after, each at
09:00 UTC). Sending twice returns 409; the database's `UNIQUE (invoice_id, kind)` makes a second
set of reminders impossible. If the email cannot be sent, the response is 502 and the invoice
stays a draft. `/mark-paid` and `/pause` cancel the reminders not yet sent; `/resume` restores
those still in the future. The client opens `GET /v1/public/invoices/{token}` without logging
in. See [ADR 0008](docs/adr/0008-email-delivery.md) and
[ADR 0009](docs/adr/0009-reminder-lifecycle.md). The reminders themselves are sent by the worker
(next pull request).

Prometheus metrics are served on port 9100 inside the Compose network only
([ADR 0004](docs/adr/0004-metrics-on-internal-port.md)).
Local passwords are generated on first run and never committed
([ADR 0003](docs/adr/0003-local-secrets-generated-by-make.md)).

## What this repository will contain

- `apps/` — the API, the reminder worker and scheduler, and the web front end
- `deploy/` — Docker Compose files for local development and production
- `infra/` — Terraform (AWS infrastructure) and Ansible (server configuration)
- `docs/` — specification, architecture, ADRs, runbooks, incident reports and evidence

The full specification is in [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md).

## Contributing locally

The toolchain runs inside WSL Ubuntu (see [ADR 0001](docs/adr/0001-local-toolchain-in-wsl.md)).
Pinned tool versions are listed in [docs/versions.md](docs/versions.md).

```bash
pipx install pre-commit==<version from docs/versions.md>
pre-commit install
pre-commit run --all-files
```

## Licence

[MIT](LICENSE)
