"""Pluggable email delivery (FR-14).

The rest of the code only knows ``EmailSender.send(OutgoingEmail)``. ``EMAIL_BACKEND`` picks the
implementation: ``smtp`` (Mailpit on the local stack) or ``ses`` (the Amazon SES v2 API, which
authenticates with the EC2 instance role, so no email password is stored anywhere; ADR 0008).

Every failure is raised as ``EmailSendError`` whose message is only the error type, so a caller
can log it without leaking an address or the body.
"""

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any, Protocol

from paynudge.config import Settings


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    reply_to: str | None = None


class EmailSendError(Exception):
    """The message was not handed over to the mail service."""


class EmailSender(Protocol):
    def send(self, email: OutgoingEmail) -> None: ...


def _one_line(value: str) -> str:
    # A newline in a header would let user-supplied text add headers (header injection).
    return " ".join(value.split())


class SmtpSender:
    """Plain SMTP to a local catcher (Mailpit). Not used in production."""

    def __init__(self, host: str, port: int, sender: str, timeout: float) -> None:
        self.host = host
        self.port = port
        self.sender = sender
        self.timeout = timeout

    def send(self, email: OutgoingEmail) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = email.to
        message["Subject"] = _one_line(email.subject)
        if email.reply_to:
            message["Reply-To"] = email.reply_to
        message.set_content(email.text)
        try:
            with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as smtp:
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailSendError(type(exc).__name__) from exc


class SesSender:
    """Amazon SES v2 ``SendEmail``. Credentials come from the default chain (instance role)."""

    def __init__(self, client: Any, sender: str) -> None:  # client: boto3 "sesv2" client
        self.client = client
        self.sender = sender

    def send(self, email: OutgoingEmail) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        request: dict[str, Any] = {
            "FromEmailAddress": self.sender,
            "Destination": {"ToAddresses": [email.to]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": _one_line(email.subject), "Charset": "UTF-8"},
                    "Body": {"Text": {"Data": email.text, "Charset": "UTF-8"}},
                }
            },
        }
        if email.reply_to:
            request["ReplyToAddresses"] = [email.reply_to]
        try:
            self.client.send_email(**request)
        except (BotoCoreError, ClientError) as exc:
            raise EmailSendError(type(exc).__name__) from exc


def build_sender(settings: Settings) -> EmailSender:
    if settings.email_backend == "ses":
        import boto3
        from botocore.config import Config

        config = Config(
            connect_timeout=settings.email_timeout_seconds,
            read_timeout=settings.email_timeout_seconds,
            retries={"max_attempts": 3, "mode": "standard"},
        )
        client = boto3.client("sesv2", region_name=settings.aws_region, config=config)
        return SesSender(client, settings.email_from)
    return SmtpSender(
        settings.smtp_host, settings.smtp_port, settings.email_from, settings.email_timeout_seconds
    )
