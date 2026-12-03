"""Liveness and readiness endpoints (FR-12)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from redis import Redis
from sqlalchemy import Engine

from paynudge.db import get_engine
from paynudge.health import database_ready, queue_ready
from paynudge.queue import get_redis

router = APIRouter(tags=["operations"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    """The process is alive. Checks nothing else, so a slow database never restarts the API."""
    return {"status": "ok"}


@router.get("/readyz")
def readyz(
    response: Response,
    engine: Annotated[Engine, Depends(get_engine)],
    queue: Annotated[Redis, Depends(get_redis)],
) -> dict[str, object]:
    """The database and the queue are reachable. Returns 503 if either is not."""
    checks = {
        "database": "ok" if database_ready(engine) else "fail",
        "queue": "ok" if queue_ready(queue) else "fail",
    }
    ready = all(result == "ok" for result in checks.values())
    response.status_code = 200 if ready else 503
    return {"status": "ready" if ready else "not_ready", "checks": checks}
