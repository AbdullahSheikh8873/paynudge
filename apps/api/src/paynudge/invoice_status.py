"""Invoice status machine (FR-05).

Allowed transitions, and nothing else:

    draft ──► sent ──► paid
               │        ▲
               ▼        │
            overdue ────┘

``paid`` is final. The action endpoints that use this (send, mark-paid) arrive in PR 5 and the
scheduler's ``sent → overdue`` in PR 6; every one of them must go through ``ensure_transition``.
"""

from enum import StrEnum


class InvoiceStatus(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"


ALLOWED_TRANSITIONS: dict[InvoiceStatus, frozenset[InvoiceStatus]] = {
    InvoiceStatus.DRAFT: frozenset({InvoiceStatus.SENT}),
    InvoiceStatus.SENT: frozenset({InvoiceStatus.PAID, InvoiceStatus.OVERDUE}),
    InvoiceStatus.OVERDUE: frozenset({InvoiceStatus.PAID}),
    InvoiceStatus.PAID: frozenset(),
}


# Sent but not paid yet: the only invoices that have live reminders.
OPEN_STATUSES = (InvoiceStatus.SENT, InvoiceStatus.OVERDUE)


class InvalidTransitionError(Exception):
    def __init__(self, current: InvoiceStatus, target: InvoiceStatus) -> None:
        super().__init__(f"cannot change an invoice from {current} to {target}")
        self.current = current
        self.target = target


def can_transition(current: InvoiceStatus, target: InvoiceStatus) -> bool:
    return target in ALLOWED_TRANSITIONS[current]


def ensure_transition(current: InvoiceStatus, target: InvoiceStatus) -> None:
    if not can_transition(current, target):
        raise InvalidTransitionError(current, target)
