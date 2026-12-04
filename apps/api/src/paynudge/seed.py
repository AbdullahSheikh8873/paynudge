"""``make seed``: create a demo user with sample clients and invoices (spec Phase 1, item 1).

Run inside the API image: ``python -m paynudge.seed``. The demo password is read from the
``DEMO_PASSWORD`` environment variable, which ``make env`` generates into deploy/local/.env; it is
never written in the code and never printed. Running the command again changes nothing.

The seed sends no email. Its sent invoice is due in the future, so no reminder is due yet.
"""

import logging
import secrets
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from paynudge.auth.passwords import hash_password
from paynudge.config import get_settings
from paynudge.db import build_engine
from paynudge.invoice_numbers import next_invoice_number
from paynudge.invoice_status import InvoiceStatus
from paynudge.logs import configure_logging
from paynudge.models import Client, Invoice, LineItem, User
from paynudge.money import total_cents
from paynudge.reminders import cancel_reminders, create_reminders

log = logging.getLogger("paynudge.seed")


class SeedSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    demo_email: str = "demo@example.com"
    demo_password: SecretStr = Field(min_length=12)


def _invoice(
    session: Session,
    user: User,
    client: Client,
    currency: str,
    issued_days_ago: int,
    due_in_days: int,
    lines: list[tuple[str, str, int]],
) -> Invoice:
    today = datetime.now(UTC).date()
    issue_date = today - timedelta(days=issued_days_ago)
    items = [
        LineItem(position=i, description=d, quantity=Decimal(q), unit_price_cents=p)
        for i, (d, q, p) in enumerate(lines, start=1)
    ]
    invoice = Invoice(
        user_id=user.id,
        client_id=client.id,
        number=next_invoice_number(session, user.id, issue_date.year),
        currency=currency,
        total_cents=total_cents((item.quantity, item.unit_price_cents) for item in items),
        issue_date=issue_date,
        due_date=today + timedelta(days=due_in_days),
        line_items=items,
    )
    session.add(invoice)
    session.flush()
    return invoice


def _mark_sent(session: Session, invoice: Invoice, when: datetime) -> None:
    invoice.status = InvoiceStatus.SENT
    invoice.sent_at = when
    invoice.public_token = secrets.token_urlsafe(32)
    session.flush()
    create_reminders(session, invoice.id, invoice.due_date)


def seed(session: Session, email: str, password: str) -> bool:
    """Create the demo data. Returns False (and changes nothing) if the user already exists."""
    if session.scalar(select(User).where(User.email == email)) is not None:
        return False
    now = datetime.now(UTC)
    user = User(
        email=email,
        password_hash=hash_password(password),
        name="Demo Freelancer",
        business_name="Demo Design Studio",
    )
    session.add(user)
    session.flush()
    jane = Client(user_id=user.id, name="Jane Doe", email="jane@acme.example", company="Acme")
    sam = Client(user_id=user.id, name="Sam Lee", email="sam@lee-partners.example")
    session.add_all([jane, sam])
    session.flush()

    _invoice(session, user, jane, "EUR", 0, 30, [("Website redesign", "1", 250000)])

    work = [("Logo design", "3", 1210), ("Consulting hours", "1.5", 8000)]
    sent = _invoice(session, user, jane, "EUR", 2, 12, work)
    _mark_sent(session, sent, now - timedelta(days=2))

    paid = _invoice(session, user, sam, "USD", 30, -10, [("Illustrations", "4", 15000)])
    _mark_sent(session, paid, now - timedelta(days=30))
    paid.status = InvoiceStatus.PAID
    paid.paid_at = now - timedelta(days=12)
    cancel_reminders(session, paid.id)

    session.commit()
    return True


def main() -> int:
    settings = get_settings()
    configure_logging("seed", settings.log_level)
    seed_settings = SeedSettings()  # type: ignore[call-arg]  # DEMO_PASSWORD from the environment
    engine = build_engine(settings)
    with Session(engine, expire_on_commit=False) as session:
        created = seed(
            session, seed_settings.demo_email, seed_settings.demo_password.get_secret_value()
        )
    engine.dispose()
    if created:
        log.info("demo data created", extra={"clients": 2, "invoices": 3})
    else:
        log.info("demo user already exists; nothing changed")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
