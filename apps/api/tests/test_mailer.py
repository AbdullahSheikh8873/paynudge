"""FR-14: the SMTP backend against the real Mailpit container, and the SES backend with botocore's
Stubber, which answers in place of AWS, so no request ever leaves the test."""

import uuid
from collections.abc import Iterator
from typing import Any

import boto3
import httpx
import pytest
from botocore.stub import Stubber

from paynudge.config import Settings
from paynudge.mailer import (
    EmailSendError,
    OutgoingEmail,
    SesSender,
    SmtpSender,
    build_sender,
)

SENDER = "PayNudge <no-reply@paynudge.localhost>"


@pytest.fixture
def mailpit(settings: Settings) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=f"http://{settings.smtp_host}:8025/api/v1", timeout=5) as api:
        yield api


def find(mailpit: httpx.Client, marker: str) -> list[dict[str, Any]]:
    """Messages whose subject contains ``marker``; other messages in Mailpit are left alone."""
    response = mailpit.get("/search", params={"query": f'subject:"{marker}"'})
    response.raise_for_status()
    return response.json()["messages"]


def smtp(settings: Settings) -> SmtpSender:
    return SmtpSender(settings.smtp_host, settings.smtp_port, SENDER, timeout=5)


# --- SMTP to Mailpit ------------------------------------------------------------------------


def test_smtp_delivers_to_mailpit(settings: Settings, mailpit: httpx.Client) -> None:
    marker = uuid.uuid4().hex
    smtp(settings).send(
        OutgoingEmail(
            to="jane@acme.example",
            subject=f"Invoice INV-2026-0001 {marker}",
            text="View the invoice: http://localhost:3000/i/abc\n",
            reply_to="freelancer@example.com",
        )
    )

    [summary] = find(mailpit, marker)
    assert [to["Address"] for to in summary["To"]] == ["jane@acme.example"]
    assert summary["From"]["Address"] == "no-reply@paynudge.localhost"
    assert [r["Address"] for r in summary["ReplyTo"]] == ["freelancer@example.com"]
    message = mailpit.get(f"/message/{summary['ID']}").json()
    assert "http://localhost:3000/i/abc" in message["Text"]


def test_a_newline_in_the_subject_cannot_add_a_header(
    settings: Settings, mailpit: httpx.Client
) -> None:
    marker = uuid.uuid4().hex
    smtp(settings).send(
        OutgoingEmail(
            to="jane@acme.example",
            subject=f"Invoice {marker}\r\nBcc: attacker@evil.example",
            text="x",
        )
    )
    [summary] = find(mailpit, marker)
    assert not summary["Bcc"]  # Mailpit reports "no Bcc" as null
    assert summary["Subject"] == f"Invoice {marker} Bcc: attacker@evil.example"


def test_smtp_failure_raises_email_send_error() -> None:
    nothing_listens = SmtpSender("127.0.0.1", 9, SENDER, timeout=2)
    with pytest.raises(EmailSendError, match="ConnectionRefusedError"):
        nothing_listens.send(OutgoingEmail(to="jane@acme.example", subject="s", text="t"))


# --- SES, stubbed: no AWS call ---------------------------------------------------------------


@pytest.fixture
def ses() -> Iterator[tuple[SesSender, Stubber]]:
    client = boto3.client("sesv2", region_name="ap-southeast-1")
    with Stubber(client) as stubber:
        yield SesSender(client, SENDER), stubber
        stubber.assert_no_pending_responses()


def test_ses_sends_one_plain_text_email(ses: tuple[SesSender, Stubber]) -> None:
    sender, stubber = ses
    stubber.add_response(
        "send_email",
        {"MessageId": "stubbed-message-id"},
        expected_params={
            "FromEmailAddress": SENDER,
            "Destination": {"ToAddresses": ["jane@acme.example"]},
            "ReplyToAddresses": ["freelancer@example.com"],
            "Content": {
                "Simple": {
                    "Subject": {"Data": "Invoice INV-2026-0001", "Charset": "UTF-8"},
                    "Body": {"Text": {"Data": "Hello", "Charset": "UTF-8"}},
                }
            },
        },
    )
    sender.send(
        OutgoingEmail(
            to="jane@acme.example",
            subject="Invoice\nINV-2026-0001",
            text="Hello",
            reply_to="freelancer@example.com",
        )
    )


def test_ses_rejection_raises_email_send_error(ses: tuple[SesSender, Stubber]) -> None:
    sender, stubber = ses
    stubber.add_client_error(
        "send_email", service_error_code="MessageRejected", http_status_code=400
    )
    # botocore names the error class after the SES error code; no address or body is included.
    with pytest.raises(EmailSendError, match=r"^MessageRejected$"):
        sender.send(OutgoingEmail(to="jane@acme.example", subject="s", text="t"))


# --- EMAIL_BACKEND selects the implementation -----------------------------------------------


def test_email_backend_selects_the_sender(settings: Settings) -> None:
    assert isinstance(
        build_sender(settings.model_copy(update={"email_backend": "smtp"})), SmtpSender
    )
    ses_sender = build_sender(
        settings.model_copy(update={"email_backend": "ses", "aws_region": "ap-southeast-1"})
    )
    assert isinstance(ses_sender, SesSender)
    assert ses_sender.client.meta.region_name == "ap-southeast-1"
    assert ses_sender.client.meta.service_model.service_name == "sesv2"
