"""Sequential invoice numbers per user and year (FR-03), e.g. ``INV-2026-0007``.

Two requests from the same user could otherwise both read "the highest number is 0006" and
both try to use 0007. To prevent that, the user's row is locked with ``SELECT ... FOR UPDATE``
before the highest number is read; a second request waits until the first commits and then
sees 0007. The unique constraint on ``(user_id, number)`` is the backstop.
"""

import uuid

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from paynudge.models import Invoice, User


def next_invoice_number(session: Session, user_id: uuid.UUID, year: int) -> str:
    """Return the next number for this user and year. Call inside the inserting transaction."""
    session.execute(select(User.id).where(User.id == user_id).with_for_update())
    prefix = f"INV-{year}-"
    sequence = cast(func.substr(Invoice.number, len(prefix) + 1), Integer)
    highest = session.scalar(
        select(func.max(sequence)).where(
            Invoice.user_id == user_id, Invoice.number.startswith(prefix)
        )
    )
    return f"{prefix}{(highest or 0) + 1:04d}"
