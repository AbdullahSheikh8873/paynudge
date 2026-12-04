"""Liveness for the worker and the scheduler, which have no HTTP port.

While a loop is healthy it touches a file (``beat``). The container health check runs
``python -m paynudge.heartbeat`` which exits 0 only if the file was touched recently. The
worker beats after every successful read from Redis, the scheduler after every successful run
and while it waits for the next one; neither beats while its database or queue is failing, so
the container turns ``unhealthy`` instead of looking fine while doing nothing.
"""

import os
import sys
import time
from pathlib import Path

DEFAULT_PATH = "/tmp/paynudge-heartbeat"  # noqa: S108  # a private tmpfs in each container
DEFAULT_MAX_AGE_SECONDS = 120


def beat(path: str) -> None:
    Path(path).touch()


def is_fresh(path: str, max_age_seconds: float, now: float | None = None) -> bool:
    try:
        modified = Path(path).stat().st_mtime
    except FileNotFoundError:
        return False
    return (time.time() if now is None else now) - modified <= max_age_seconds


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    max_age = float(args[0]) if args else DEFAULT_MAX_AGE_SECONDS
    path = os.environ.get("HEARTBEAT_FILE", DEFAULT_PATH)
    return 0 if is_fresh(path, max_age) else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
