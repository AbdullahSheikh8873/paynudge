"""Dashboard totals (US-08): outstanding amount, overdue count and reminders sent.

Every number is scoped to the logged-in user (FR-02). Amounts are never converted between
currencies (spec Section 2.3), so the outstanding total is one line per currency.
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from paynudge.api.deps import CurrentUser, DbSession
from paynudge.currencies import MINOR_UNITS
from paynudge.invoice_status import OPEN_STATUSES, InvoiceStatus
from paynudge.models import Invoice, Reminder
from paynudge.reminder_enums import ReminderStatus

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])


class CurrencyTotal(BaseModel):
    currency: str
    minor_units: int = Field(description="Decimal places of the currency: 2 for EUR, 0 for JPY")
    total_cents: int = Field(description="Sum of sent and overdue invoices, in minor units")
    invoices: int


class Dashboard(BaseModel):
    outstanding: list[CurrencyTotal] = Field(description="Sent or overdue, one line per currency")
    overdue_count: int
    reminders_sent: int


@router.get("", response_model=Dashboard)
def dashboard(user: CurrentUser, session: DbSession) -> Dashboard:
    outstanding = session.execute(
        select(Invoice.currency, func.sum(Invoice.total_cents), func.count())
        .where(Invoice.user_id == user.id, Invoice.status.in_(OPEN_STATUSES))
        .group_by(Invoice.currency)
        .order_by(Invoice.currency)
    ).all()
    overdue = session.scalar(
        select(func.count())
        .select_from(Invoice)
        .where(Invoice.user_id == user.id, Invoice.status == InvoiceStatus.OVERDUE)
    )
    sent = session.scalar(
        select(func.count())
        .select_from(Reminder)
        .join(Invoice, Invoice.id == Reminder.invoice_id)
        .where(Invoice.user_id == user.id, Reminder.status == ReminderStatus.SENT)
    )
    return Dashboard(
        outstanding=[
            CurrencyTotal(
                currency=currency,
                minor_units=MINOR_UNITS[currency],
                total_cents=int(total),
                invoices=count,
            )
            for currency, total, count in outstanding
        ],
        overdue_count=overdue or 0,
        reminders_sent=sent or 0,
    )
