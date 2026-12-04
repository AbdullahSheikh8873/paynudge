"""Text of the emails sent to a client. Plain text only (no HTML, no tracking)."""

from datetime import date

from paynudge.mailer import OutgoingEmail
from paynudge.models import Client, Invoice, User
from paynudge.money import format_amount


def public_link(base_url: str, token: str) -> str:
    """The client's link to the public invoice page of the web app (apps/web/src/app/i/[token])."""
    return f"{base_url.rstrip('/')}/i/{token}"


def invoice_email(invoice: Invoice, client: Client, user: User, link: str) -> OutgoingEmail:
    sender = user.business_name or user.name
    amount = format_amount(invoice.total_cents, invoice.currency)
    text = (
        f"Hello {client.name},\n\n"
        f"{sender} has sent you invoice {invoice.number} for {amount}, "
        f"due on {invoice.due_date.isoformat()}.\n\n"
        f"View the invoice: {link}\n\n"
        f"Reply to this email to contact {sender}.\n"
    )
    return OutgoingEmail(
        to=client.email,
        subject=f"Invoice {invoice.number} from {sender}",
        text=text,
        reply_to=user.email,
    )


def reminder_email(
    invoice: Invoice, client: Client, user: User, link: str, today: date
) -> OutgoingEmail:
    """A reminder (US-06). The wording comes from the real date when it is sent, not from the
    reminder kind, and it always states the due date, so it stays true even when the email goes
    out late (after a retry or a scheduler outage)."""
    sender = user.business_name or user.name
    amount = format_amount(invoice.total_cents, invoice.currency)
    due = invoice.due_date.isoformat()
    if today < invoice.due_date:
        subject = f"Reminder: invoice {invoice.number} is due on {due}"
        state = f"is due on {due}"
    elif today == invoice.due_date:
        subject = f"Invoice {invoice.number} is due today"
        state = f"is due today, {due}"
    else:
        subject = f"Overdue: invoice {invoice.number} was due on {due}"
        state = f"was due on {due} and is still open"
    text = (
        f"Hello {client.name},\n\n"
        f"This is a friendly reminder from {sender}: invoice {invoice.number} "
        f"for {amount} {state}.\n\n"
        f"View the invoice: {link}\n\n"
        f"If you have already paid, please ignore this message. "
        f"Reply to this email to contact {sender}.\n"
    )
    return OutgoingEmail(to=client.email, subject=subject, text=text, reply_to=user.email)
