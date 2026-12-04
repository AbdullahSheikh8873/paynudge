"""SIGTERM (``docker compose stop``) and SIGINT only set the stop event; the loops then finish
the reminder in hand and exit."""

import signal
from collections.abc import Iterator

import pytest

from paynudge.lifecycle import stop_event_on_signals, utc_now


@pytest.fixture
def restore_handlers() -> Iterator[None]:
    saved = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    yield
    for sig, handler in saved.items():
        signal.signal(sig, handler)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_a_stop_signal_sets_the_event(restore_handlers: None, sig: signal.Signals) -> None:
    stop = stop_event_on_signals()
    assert not stop.is_set()
    signal.raise_signal(sig)
    assert stop.is_set()


def test_the_clock_is_timezone_aware_utc() -> None:
    assert utc_now().utcoffset() is not None
    assert utc_now().utcoffset().total_seconds() == 0  # type: ignore[union-attr]
