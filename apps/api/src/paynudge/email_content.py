"""Text of the emails sent to a client. Plain text only (no HTML, no tracking)."""

from paynudge.mailer import OutgoingEmail
from paynudge.models import Client, Invoice, User
from paynudge.money import format_amount


def public_link(base_url: str, token: str) -> str:
    """The client's link to the invoice page of the web app (the page itself arrives in PR 8)."""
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
