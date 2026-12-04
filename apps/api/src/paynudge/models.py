"""SQLAlchemy models (spec Section 3.5). More tables are added in later Phase 1 pull requests.

Alembic reads ``Base.metadata`` from here, so every model must be defined or imported here.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from paynudge.db import Base
from paynudge.invoice_status import InvoiceStatus
from paynudge.reminder_enums import ReminderKind, ReminderStatus

__all__ = ["Base", "Client", "Invoice", "LineItem", "Reminder", "User"]


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    # citext: case-insensitive, so Ann@Example.com and ann@example.com are the same account.
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    business_name: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Client(Base):
    """A freelancer's customer. Never deleted, only archived, so old invoices keep their client."""

    __tablename__ = "clients"
    # Every query filters by owner and usually by "not archived" (spec Section 3.5).
    __table_args__ = (Index("ix_clients_user_id_archived_at", "user_id", "archived_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text)
    company: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


invoice_status_type = Enum(
    InvoiceStatus,
    name="invoice_status",
    values_callable=lambda statuses: [status.value for status in statuses],
)


class Invoice(Base):
    """An invoice. Money is integer minor units plus an ISO 4217 code, never a float (FR-04)."""

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("user_id", "number"),  # FR-03: numbers are unique per user
        Index("ix_invoices_status_due_date", "status", "due_date"),
        CheckConstraint("total_cents >= 0", name="total_cents_non_negative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint("due_date >= issue_date", name="due_on_or_after_issue"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id", ondelete="RESTRICT"))
    number: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(CHAR(3))
    total_cents: Mapped[int] = mapped_column(BigInteger)
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[InvoiceStatus] = mapped_column(
        invoice_status_type, default=InvoiceStatus.DRAFT, server_default=InvoiceStatus.DRAFT.value
    )
    paused: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    public_token: Mapped[str | None] = mapped_column(Text, unique=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    line_items: Mapped[list["LineItem"]] = relationship(
        order_by="LineItem.position", cascade="all, delete-orphan", lazy="selectin"
    )


class LineItem(Base):
    __tablename__ = "line_items"
    __table_args__ = (
        UniqueConstraint("invoice_id", "position"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price_cents >= 0", name="unit_price_cents_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    description: Mapped[str] = mapped_column(Text)
    # Exact decimal, e.g. 1.5 hours. Never a float.
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price_cents: Mapped[int] = mapped_column(BigInteger)
    position: Mapped[int] = mapped_column(Integer)


def _pg_enum[E: StrEnum](enum_class: type[E], name: str) -> Enum:
    return Enum(enum_class, name=name, values_callable=lambda members: [m.value for m in members])


class Reminder(Base):
    """One scheduled reminder email (FR-07). See paynudge/reminders.py."""

    __tablename__ = "reminders"
    __table_args__ = (
        # The idempotency guarantee: one reminder of each kind per invoice, enforced by the
        # database, whatever the application does.
        UniqueConstraint("invoice_id", "kind"),
        # The scheduler's query: pending reminders whose time has come.
        Index("ix_reminders_status_scheduled_for", "status", "scheduled_for"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"))
    kind: Mapped[ReminderKind] = mapped_column(_pg_enum(ReminderKind, "reminder_kind"))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[ReminderStatus] = mapped_column(
        _pg_enum(ReminderStatus, "reminder_status"),
        default=ReminderStatus.PENDING,
        server_default=ReminderStatus.PENDING.value,
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    # Not in spec Section 3.5; added in PR 6 (ADR 0010). When the scheduler last pushed the id
    # to Redis, so a message lost from the queue is pushed again after a while.
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # After a failed send: not before this time (growing delay, FR-11). NULL = no delay.
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
