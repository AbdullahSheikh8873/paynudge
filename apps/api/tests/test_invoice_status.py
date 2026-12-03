"""FR-05: exactly four transitions are allowed; all other 12 status pairs are rejected."""

import itertools

import pytest

from paynudge.invoice_status import (
    InvalidTransitionError,
    InvoiceStatus,
    can_transition,
    ensure_transition,
)

DRAFT, SENT = InvoiceStatus.DRAFT, InvoiceStatus.SENT
PAID, OVERDUE = InvoiceStatus.PAID, InvoiceStatus.OVERDUE
# Copied from FR-05 in the spec, not from the code under test.
ALLOWED = {(DRAFT, SENT), (SENT, PAID), (SENT, OVERDUE), (OVERDUE, PAID)}
ALL_PAIRS = list(itertools.product(InvoiceStatus, repeat=2))


def test_there_are_sixteen_pairs() -> None:
    assert len(ALL_PAIRS) == 16


@pytest.mark.parametrize(("current", "target"), sorted(ALLOWED))
def test_allowed_transition(current: InvoiceStatus, target: InvoiceStatus) -> None:
    assert can_transition(current, target)
    ensure_transition(current, target)  # does not raise


@pytest.mark.parametrize(("current", "target"), [pair for pair in ALL_PAIRS if pair not in ALLOWED])
def test_rejected_transition(current: InvoiceStatus, target: InvoiceStatus) -> None:
    assert not can_transition(current, target)
    with pytest.raises(InvalidTransitionError) as error:
        ensure_transition(current, target)
    assert error.value.current == current
    assert error.value.target == target


def test_paid_is_final() -> None:
    assert not any(can_transition(PAID, target) for target in InvoiceStatus)
