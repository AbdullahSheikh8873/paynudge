# 0005. Tests run against real PostgreSQL and Redis containers

- Status: Accepted
- Date: 2026-12-03

## Context
The most important behaviour to prove is reminder idempotency (FR-09, P1-AC-03), which relies on
PostgreSQL row locks (`SELECT ... FOR UPDATE`), a unique constraint and transactions. SQLite does
not support `FOR UPDATE`, and in-memory fakes would test the fake, not the database.

## Options considered
1. **SQLite and `fakeredis`** — fast and needs no Docker, but cannot prove the locking behaviour.
2. **Testcontainers** — starts containers from pytest; a new library and a second way of
   running containers next to Compose.
3. **The Compose stack's own PostgreSQL and Redis** — `make test` runs the test image as a
   Compose service (`api-test`, profile `test`) on the same network.

## Decision
Option 3. The test session drops and recreates a separate database, `paynudge_test`, and builds
it with the real Alembic migrations, so every run also tests the migrations. Redis tests use
database 15 and flush it around each test. The fixture refuses to run unless the database name
ends in `_test`.

## Consequences
- `make test` needs Docker running; no Python is needed on the host.
- Development data in the `paynudge` database is never touched by tests.
- In Phase 2, CI runs the same `make test`, so local and CI tests behave the same way.
