# 0008. Email delivery: an adapter, Mailpit locally, the SES API with the instance role in production

- Status: Accepted
- Date: 2026-12-04

## Context
FR-14: email delivery must be pluggable through configuration, SMTP to Mailpit locally and
Amazon SES in production. US-04: sending an invoice emails the client a public link. The
approved Phase 1 plan chose the SES API through boto3. Phase 3 of the specification (step 3)
lists `SES_SMTP_USER` and `SES_SMTP_PASSWORD` among the SSM parameters, which assumes the SES
SMTP interface instead.

## Decisions

**1. One interface, two implementations.** `paynudge/mailer.py` defines
`EmailSender.send(OutgoingEmail)`. `EMAIL_BACKEND=smtp` uses `SmtpSender` (Python's `smtplib`,
no login, no TLS: it only ever talks to Mailpit inside the Compose network). `EMAIL_BACKEND=ses`
uses `SesSender`, which calls the SES v2 `SendEmail` API with boto3. Every failure becomes
`EmailSendError` carrying only the error class name, so it can be logged without an address
or the message text.

**2. SES through the API, not SMTP.** boto3 takes credentials from the EC2 instance role
(Phase 3), so **no email password exists**: nothing to put in SSM, rotate or leak. The SES SMTP
interface would need an IAM user with a long-lived access key turned into an SMTP password,
which goes against the specification's "no static AWS credentials" principle (Section 4). Consequence for Phase 3: the
`SES_SMTP_USER` and `SES_SMTP_PASSWORD` parameters will not be created; the instance role gets
`ses:SendEmail` on the verified identity instead.

**3. The invoice email is sent inside the `/send` request, before the commit.** The request
locks the invoice row, sets it to `sent`, creates the public token and the four reminders,
sends the email, and only then commits. If the mail service fails, everything is rolled back:
the response is 502 and the invoice is still a draft, so the user can simply press Send again.

**4. Plain text only, no header injection.** Subjects include user-entered names, so every
line break in a subject is replaced by a space before it becomes a header (tested against
Mailpit with a `\r\nBcc:` attempt). The email has a `Reply-To` of the freelancer, so the client
can answer without the freelancer's address being the sender (SES would reject an unverified
sender).

**5. Mailpit is local-only.** Its web UI is published on `127.0.0.1:8025`; its SMTP port is
reachable only inside the Compose network. It runs as `nobody` with all capabilities dropped.

## Options rejected
- SES SMTP interface: needs a stored SMTP password (see 2).
- Sending the invoice email from the worker: the user would get "sent" before anything was
  sent, and a failure would be invisible in the UI. Reminders do go through the worker (PR 6).
- Committing first and emailing afterwards: a failed email would leave a "sent" invoice the
  client never received.

## Consequences
- **Image size:** boto3 and botocore add about 37 MB installed; the API image grows from
  about 213 MB to about 259 MB unpacked (87 MB compressed), still under the 300 MB limit of
  NFR-02. Evidence: `docs/evidence/p1/pr5-image-size.txt`.
- **Honest limit:** if the email is accepted but the commit then fails (database lost at that
  exact moment), the client has a link that does not work yet; the user sees an error and
  sends again, which creates a new link. This needs a database failure inside a window of a
  few milliseconds and does not affect reminders.
- Tests never call AWS: the SES adapter is tested with botocore's `Stubber`, and the SMTP
  adapter against the real Mailpit container.
