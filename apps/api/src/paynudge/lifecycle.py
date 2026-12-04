"""Clean shutdown for the long-running worker and scheduler processes.

``docker compose stop`` sends SIGTERM. The handler only sets an event; the loops check it
between steps, so a reminder that is being sent is finished and committed before the process
exits, never cut off half-way.
"""

import signal
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from types import FrameType

# The loops take the time from a clock function, so tests can run them at a chosen time.
Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def stop_event_on_signals() -> threading.Event:
    stop = threading.Event()

    def handle(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, handle)
    signal.signal(signal.SIGINT, handle)
    return stop
