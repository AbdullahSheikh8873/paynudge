"""Invoice management (US-03, FR-02, FR-03, FR-04, FR-05).

Here an invoice can be created, listed, read and edited while it is still a draft. Sending,
marking paid, pausing and resuming are action endpoints in ``invoice_actions.py``.
"""

import logging
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, Self

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from paynudge.api.deps import CurrentUser, DbSession
from paynudge.api.scoping import get_owned
from paynudge.currencies import MINOR_UNITS, is_currency
from paynudge.invoice_numbers import next_invoice_number
from paynudge.invoice_status import InvoiceStatus
from paynudge.models import Client, Invoice, LineItem
from paynudge.money import line_amount_cents, total_cents

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/invoices", tags=["invoices"])

MAX_UNIT_PRICE_CENTS = 10**12  # 10 billion in a 2-decimal currency
MAX_LINE_ITEMS = 100


def _reject_float(value: Any) -> Any:
    # JSON 1.1 becomes a binary float before we see it. Make the client send "1.1" instead.
    if isinstance(value, float | bool):
        raise ValueError('send the quantity as a string such as "1.5" or an integer')
    return value


def _known_currency(code: str) -> str:
    if not is_currency(code):
        raise ValueError("not an active ISO 4217 currency code")
    return code


Quantity = Annotated[
    Decimal,
    BeforeValidator(_reject_float),
    Field(gt=0, le=Decimal(1_000_000), decimal_places=3),
]
# strict: a JSON float such as 10.5 or a string such as "1050" is rejected, not converted.
Cents = Annotated[int, Field(strict=True, ge=0, le=MAX_UNIT_PRICE_CENTS)]
Currency = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$"),
    AfterValidator(_known_currency),
]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class LineItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: Description
    quantity: Quantity
    unit_price_cents: Cents


LineItems = Annotated[list[LineItemIn], Field(min_length=1, max_length=MAX_LINE_ITEMS)]


class InvoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: uuid.UUID
    currency: Currency
    issue_date: date | None = Field(default=None, description="Defaults to today (UTC)")
    due_date: date
    line_items: LineItems


class InvoiceUpdate(BaseModel):
    """PATCH a draft: only the fields sent change. ``line_items`` replaces the whole list."""

    model_config = ConfigDict(extra="forbid")

    client_id: uuid.UUID | None = None
    currency: Currency | None = None
    issue_date: date | None = None
    due_date: date | None = None
    line_items: LineItems | None = None

    @model_validator(mode="after")
    def no_nulls(self) -> Self:
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class LineItemOut(BaseModel):
    id: uuid.UUID
    position: int
    description: str
    quantity: str = Field(description='Exact decimal as a string, e.g. "1.5"')
    unit_price_cents: int
    amount_cents: int = Field(description="quantity x unit price, rounded half-up")


def _plain(quantity: Decimal) -> str:
    """1.500 -> "1.5", 1000000 -> "1000000" (never "1E+6")."""
    return f"{quantity.normalize():f}"


class InvoiceSummary(BaseModel):
    id: uuid.UUID
    number: str
    client_id: uuid.UUID
    currency: str
    minor_units: int = Field(description="Decimal places of the currency: 2 for EUR, 0 for JPY")
    total_cents: int = Field(description="Total in integer minor units of the currency")
    issue_date: date
    due_date: date
    status: InvoiceStatus
    paused: bool
    sent_at: datetime | None
    paid_at: datetime | None
    created_at: datetime


class InvoiceOut(InvoiceSummary):
    line_items: list[LineItemOut]


def _summary_fields(invoice: Invoice) -> dict[str, Any]:
    return {
        "id": invoice.id,
        "number": invoice.number,
        "client_id": invoice.client_id,
        "currency": invoice.currency,
        "minor_units": MINOR_UNITS[invoice.currency],
        "total_cents": invoice.total_cents,
        "issue_date": invoice.issue_date,
        "due_date": invoice.due_date,
        "status": invoice.status,
        "paused": invoice.paused,
        "sent_at": invoice.sent_at,
        "paid_at": invoice.paid_at,
        "created_at": invoice.created_at,
    }


def line_items_out(invoice: Invoice) -> list[LineItemOut]:
    return [
        LineItemOut(
            id=line.id,
            position=line.position,
            description=line.description,
            quantity=_plain(line.quantity),
            unit_price_cents=line.unit_price_cents,
            amount_cents=line_amount_cents(line.quantity, line.unit_price_cents),
        )
        for line in invoice.line_items
    ]


def invoice_out(invoice: Invoice) -> InvoiceOut:
    return InvoiceOut(**_summary_fields(invoice), line_items=line_items_out(invoice))


def _active_client(session: Session, client_id: uuid.UUID, user_id: uuid.UUID) -> Client:
    client = get_owned(session, Client, client_id, user_id)  # another user's client: 404
    if client.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Client is archived")
    return client


def _build_lines(items: list[LineItemIn]) -> list[LineItem]:
    return [
        LineItem(
            position=position,
            description=item.description,
            quantity=item.quantity,
            unit_price_cents=item.unit_price_cents,
        )
        for position, item in enumerate(items, start=1)
    ]


def _check_dates(issue_date: date, due_date: date) -> None:
    if due_date < issue_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "due_date cannot be before issue_date"
        )


@router.get("", response_model=list[InvoiceSummary])
def list_invoices(
    user: CurrentUser,
    session: DbSession,
    invoice_status: Annotated[InvoiceStatus | None, Query(alias="status")] = None,
) -> list[InvoiceSummary]:
    query = select(Invoice).where(Invoice.user_id == user.id)
    if invoice_status is not None:
        query = query.where(Invoice.status == invoice_status)
    query = query.order_by(Invoice.issue_date.desc(), Invoice.number.desc())
    return [InvoiceSummary(**_summary_fields(i)) for i in session.scalars(query)]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=InvoiceOut)
def create_invoice(body: InvoiceCreate, user: CurrentUser, session: DbSession) -> InvoiceOut:
    _active_client(session, body.client_id, user.id)
    issue_date = body.issue_date or datetime.now(UTC).date()
    _check_dates(issue_date, body.due_date)

    lines = _build_lines(body.line_items)
    invoice = Invoice(
        user_id=user.id,
        client_id=body.client_id,
        number=next_invoice_number(session, user.id, issue_date.year),
        currency=body.currency,
        total_cents=total_cents((line.quantity, line.unit_price_cents) for line in lines),
        issue_date=issue_date,
        due_date=body.due_date,
        line_items=lines,
    )
    session.add(invoice)
    session.commit()
    log.info("invoice created", extra={"user_id": str(user.id), "invoice_id": str(invoice.id)})
    return invoice_out(invoice)


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: uuid.UUID, user: CurrentUser, session: DbSession) -> InvoiceOut:
    return invoice_out(get_owned(session, Invoice, invoice_id, user.id))


@router.patch("/{invoice_id}", response_model=InvoiceOut)
def update_invoice(
    invoice_id: uuid.UUID, body: InvoiceUpdate, user: CurrentUser, session: DbSession
) -> InvoiceOut:
    invoice = get_owned(session, Invoice, invoice_id, user.id)
    if invoice.status != InvoiceStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only draft invoices can be edited")

    if body.client_id is not None and body.client_id != invoice.client_id:
        _active_client(session, body.client_id, user.id)
        invoice.client_id = body.client_id
    if body.currency is not None:
        invoice.currency = body.currency
    if body.issue_date is not None:
        invoice.issue_date = body.issue_date
    if body.due_date is not None:
        invoice.due_date = body.due_date
    _check_dates(invoice.issue_date, invoice.due_date)

    if body.line_items is not None:
        # Delete the old lines first: inserting new ones with the same positions before the
        # delete would break the (invoice_id, position) unique constraint.
        invoice.line_items.clear()
        session.flush()
        invoice.line_items.extend(_build_lines(body.line_items))
        invoice.total_cents = total_cents(
            (line.quantity, line.unit_price_cents) for line in invoice.line_items
        )

    session.commit()
    return invoice_out(invoice)
