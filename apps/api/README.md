# PayNudge API

FastAPI application, plus (from Phase 1 PR 6) the reminder worker and scheduler, which share
this package.

| Path | Contents |
|---|---|
| `src/paynudge/` | Application code |
| `alembic/` | Database migrations, run by the one-shot `migrations` container |
| `tests/` | pytest suite, run against real PostgreSQL and Redis containers |

Run everything from the repository root with `make` (see the root README). Dependencies are
managed with [uv](https://docs.astral.sh/uv/) and locked in `uv.lock`.
