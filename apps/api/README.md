# PayNudge API

FastAPI application, plus the reminder worker and scheduler, which share this package. The worker
and scheduler are packaged in their own image by [`apps/worker/Dockerfile`](../worker/Dockerfile).

| Path | Contents |
|---|---|
| `src/paynudge/` | Application code |
| `src/paynudge/scheduler.py` | `python -m paynudge.scheduler [--once]`: queues due reminders |
| `src/paynudge/worker.py` | `python -m paynudge.worker`: sends queued reminders |
| `alembic/` | Database migrations, run by the one-shot `migrations` container |
| `tests/` | pytest suite, run against real PostgreSQL, Redis and Mailpit containers |

Run everything from the repository root with `make` (see the root README). Dependencies are
managed with [uv](https://docs.astral.sh/uv/) and locked in `uv.lock`.
