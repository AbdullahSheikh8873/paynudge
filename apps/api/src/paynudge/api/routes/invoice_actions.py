"""Invoice actions: send, mark paid, pause and resume (US-04, US-07, US-09, FR-05..FR-07, FR-10).

Every action locks the invoice row (``SELECT ... FOR UPDATE``) before it reads the status, so two
requests for the same invoice run one after the other, and every status change goes through the
FR-05 status machine.
"""

import logging
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status

from paynudge.api.deps import AppSettings, CurrentUser, DbSession, Mailer
from paynudge.api.routes.invoices import InvoiceOut, invoice_out
from paynudge.api.scoping import get_owned
from paynudge.email_content import invoice_email, public_link
from paynudge.invoice_status import InvalidTransitionError, InvoiceStatus, ensure_transition
from paynudge.mailer import EmailSendError
from paynudge.models import Client, Invoice
from paynudge.reminders import cancel_reminders, create_reminders, restore_reminders

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/invoices", tags=["invoice actions"])

# FR-06: 32 random bytes = 256 bits, URL-safe text of 43 characters.
PUBLIC_TOKEN_BYTES = 32
OPEN_STATUSES = (InvoiceStatus.SENT, InvoiceStatus.OVERDUE)


def _transition(invoice: Invoice, target: InvoiceStatus) -> None:
    try:
        ensure_transition(invoice.status, target)
    except InvalidTransitionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Invoice is {invoice.status}") from exc
    invoice.status = target


def _require_open(invoice: Invoice) -> None:
    if invoice.status not in OPEN_STATUSES:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only sent or overdue invoices have reminders"
        )


def _log(event: str, invoice: Invoice, **fields: object) -> None:
    log.info(
        event, extra={"invoice_id": str(invoice.id), "user_id": str(invoice.user_id), **fields}
    )


@router.post("/{invoice_id}/send", response_model=InvoiceOut)
def send_invoice(
    invoice_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    mailer: Mailer,
) -> InvoiceOut:
    """Email the client a public link and schedule the four reminders.

    The email is sent before the commit: if it fails, the transaction is rolled back, the
    invoice stays a draft and the response is 502, so the user can simply try again.
    """
    invoice = get_owned(session, Invoice, invoice_id, user.id, lock=True)
    _transition(invoice, InvoiceStatus.SENT)  # a second send: 409
    client = session.get(Client, invoice.client_id)
    if client is None or client.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Client is archived")

    invoice.sent_at = datetime.now(UTC)
    invoice.public_token = secrets.token_urlsafe(PUBLIC_TOKEN_BYTES)
    session.flush()
    created = create_reminders(session, invoice.id, invoice.due_date)

    link = public_link(settings.public_base_url, invoice.public_token)
    try:
        mailer.send(invoice_email(invoice, client, user, link))
    except EmailSendError as exc:
        session.rollback()
        log.warning(
            "invoice email failed", extra={"invoice_id": str(invoice_id), "error": str(exc)}
        )
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The email could not be sent. The invoice is still a draft; try again later.",
        ) from exc

    session.commit()
    _log("invoice sent", invoice, reminders_created=created)
    return invoice_out(invoice)


@router.post("/{invoice_id}/mark-paid", response_model=InvoiceOut)
def mark_paid(invoice_id: uuid.UUID, user: CurrentUser, session: DbSession) -> InvoiceOut:
    """US-07: mark paid and cancel every reminder not yet sent (FR-10)."""
    invoice = get_owned(session, Invoice, invoice_id, user.id, lock=True)
    _transition(invoice, InvoiceStatus.PAID)  # only sent or overdue invoices can be paid
    invoice.paid_at = datetime.now(UTC)
    cancelled = cancel_reminders(session, invoice.id)
    session.commit()
    _log("invoice paid", invoice, reminders_cancelled=cancelled)
    return invoice_out(invoice)


@router.post("/{invoice_id}/pause", response_model=InvoiceOut)
def pause(invoice_id: uuid.UUID, user: CurrentUser, session: DbSession) -> InvoiceOut:
    """US-09: stop the reminders of one invoice (FR-10). Pausing twice changes nothing."""
    invoice = get_owned(session, Invoice, invoice_id, user.id, lock=True)
    _require_open(invoice)
    if not invoice.paused:
        invoice.paused = True
        cancelled = cancel_reminders(session, invoice.id)
        session.commit()
        _log("reminders paused", invoice, reminders_cancelled=cancelled)
    return invoice_out(invoice)


@router.post("/{invoice_id}/resume", response_model=InvoiceOut)
def resume(invoice_id: uuid.UUID, user: CurrentUser, session: DbSession) -> InvoiceOut:
    """Restart reminders. Only those still in the future come back; missed ones stay cancelled."""
    invoice = get_owned(session, Invoice, invoice_id, user.id, lock=True)
    _require_open(invoice)
    if invoice.paused:
        invoice.paused = False
        restored = restore_reminders(session, invoice.id, datetime.now(UTC))
        session.commit()
        _log("reminders resumed", invoice, reminders_restored=restored)
    return invoice_out(invoice)
