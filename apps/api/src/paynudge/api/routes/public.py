"""The client-facing invoice view (US-05). No login: the 256-bit token in the URL is the key.

The response contains no internal ids and no email addresses: only what the client needs to
see what is owed and by when. An unknown token and a malformed one both return 404.
"""

from datetime import date

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from paynudge.api.deps import DbSession
from paynudge.api.routes.invoices import line_items_out
from paynudge.currencies import MINOR_UNITS
from paynudge.invoice_status import InvoiceStatus
from paynudge.models import Client, Invoice, User

router = APIRouter(prefix="/v1/public", tags=["public"])
MAX_TOKEN_LENGTH = 128

# The page must not be cached by a shared proxy, indexed, or leak its URL to other sites.
PRIVATE_PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


class PublicLineItem(BaseModel):
    description: str
    quantity: str
    unit_price_cents: int
    amount_cents: int


class PublicInvoice(BaseModel):
    number: str
    status: InvoiceStatus
    from_name: str = Field(description="The freelancer's business name, or their name")
    client_name: str
    currency: str
    minor_units: int
    total_cents: int
    issue_date: date
    due_date: date
    line_items: list[PublicLineItem]


@router.get("/invoices/{token}", response_model=PublicInvoice)
def public_invoice(token: str, session: DbSession, response: Response) -> PublicInvoice:
    response.headers.update(PRIVATE_PAGE_HEADERS)
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, "Not found", headers=PRIVATE_PAGE_HEADERS)
    if len(token) > MAX_TOKEN_LENGTH:  # real tokens are 43 characters; skip the lookup
        raise not_found
    row = session.execute(
        select(Invoice, Client.name, User.business_name, User.name)
        .join(Client, Client.id == Invoice.client_id)
        .join(User, User.id == Invoice.user_id)
        .where(Invoice.public_token == token)
    ).one_or_none()
    if row is None:
        raise not_found
    invoice, client_name, business_name, user_name = row
    return PublicInvoice(
        number=invoice.number,
        status=invoice.status,
        from_name=business_name or user_name,
        client_name=client_name,
        currency=invoice.currency,
        minor_units=MINOR_UNITS[invoice.currency],
        total_cents=invoice.total_cents,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        line_items=[
            PublicLineItem(**line.model_dump(exclude={"id", "position"}))
            for line in line_items_out(invoice)
        ],
    )
