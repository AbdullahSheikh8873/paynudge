"""Phase 1 end-to-end smoke check against the running Compose stack (``make e2e``).

Runs in the ``e2e`` container on the Compose network and walks the Phase 1 flow as a freelancer
and their client would: register, add a client, create an overdue invoice, send it, open the
public link, run the scheduler, mark the invoice paid, read the dashboard. It checks the email
count in Mailpit at each step: one invoice email, then exactly one reminder (P1-AC-02), and no
duplicate when the scheduler runs again (FR-09).

Only fake data is used: random ``e2e-<run>-...@example.com`` addresses and a random password that
is never printed. The report shows no token, password or id. Not named ``test_*``, so pytest does
not collect it.
"""

import os
import re
import secrets
import subprocess
import sys
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from paynudge.config import get_settings
from paynudge.db import build_engine
from paynudge.models import Reminder

API = os.environ.get("E2E_API_URL", "http://api:8000")
WEB = os.environ.get("E2E_WEB_URL", "http://web:3000")
MAILPIT = os.environ.get("E2E_MAILPIT_URL", "http://mailpit:8025")
EMAIL_WAIT_SECONDS = 60  # the worker polls the queue every 5 seconds
QUIET_SECONDS = 8  # how long "no further email" is watched for
TOKEN_IN_LINK = re.compile(r"/i/([A-Za-z0-9_-]{43})\b")


class CheckFailed(Exception):
    pass


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def status_of(response: httpx.Response, expected: int, what: str) -> dict[str, Any]:
    expect(
        response.status_code == expected,
        f"{what}: HTTP {response.status_code}, expected {expected}",
    )
    return response.json() if response.content else {}


@dataclass
class Run:
    run_id: str = field(default_factory=lambda: f"e2e-{secrets.token_hex(4)}")
    password: str = field(default_factory=lambda: secrets.token_urlsafe(18))
    http: httpx.Client = field(default_factory=lambda: httpx.Client(timeout=15))
    state: dict[str, Any] = field(default_factory=dict)

    def email(self, who: str) -> str:
        return f"{self.run_id}-{who}@example.com"

    def api(
        self, method: str, path: str, token: str | None = None, **kwargs: Any
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.http.request(method, API + path, headers=headers, **kwargs)

    def register_and_login(self, who: str) -> str:
        email = self.email(who)
        body = {"email": email, "password": self.password, "name": f"E2E {who.title()}"}
        status_of(self.api("POST", "/v1/auth/register", json=body), 201, f"register {who}")
        login = {"email": email, "password": self.password}
        tokens = status_of(self.api("POST", "/v1/auth/login", json=login), 200, f"log in {who}")
        return tokens["access_token"]

    def client_emails(self) -> list[dict[str, Any]]:
        """Every message Mailpit holds for this run's client (other runs are ignored)."""
        query = {"query": f'to:"{self.email("client")}"', "limit": "50"}
        found = status_of(
            self.http.get(f"{MAILPIT}/api/v1/search", params=query), 200, "Mailpit search"
        )
        return sorted(found.get("messages") or [], key=lambda message: message["Created"])

    def wait_for_emails(self, count: int) -> list[dict[str, Any]]:
        deadline = time.monotonic() + EMAIL_WAIT_SECONDS
        while len(self.client_emails()) < count and time.monotonic() < deadline:
            time.sleep(1)
        # Then watch a little longer: "exactly" also means no extra email arrives late.
        time.sleep(QUIET_SECONDS)
        messages = self.client_emails()
        expect(len(messages) == count, f"{len(messages)} emails to the client, expected {count}")
        return messages

    def invoice(self) -> dict[str, Any]:
        path = f"/v1/invoices/{self.state['invoice_id']}"
        return status_of(self.api("GET", path, self.state["alice"]), 200, "read the invoice")

    def dashboard(self) -> dict[str, Any]:
        return status_of(self.api("GET", "/v1/dashboard", self.state["alice"]), 200, "dashboard")

    def reminder_statuses(self) -> dict[str, int]:
        """The reminders of the invoice by status, read from the database."""
        engine = build_engine(get_settings())
        try:
            with Session(engine) as session:
                rows = session.execute(
                    select(Reminder.status, func.count())
                    .where(Reminder.invoice_id == uuid.UUID(self.state["invoice_id"]))
                    .group_by(Reminder.status)
                ).all()
        finally:
            engine.dispose()
        return {str(status): count for status, count in sorted(rows)}


def run_scheduler_once() -> None:
    """The scheduler container's own command, ``python -m paynudge.scheduler --once``."""
    env = {**os.environ, "SERVICE_NAME": "scheduler-e2e"}
    result = subprocess.run(  # a fixed command: this interpreter and a module name
        [sys.executable, "-m", "paynudge.scheduler", "--once"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    expect(result.returncode == 0, f"scheduler exited with {result.returncode}")


# --- the steps ------------------------------------------------------------------------------


def step_stack_is_up(run: Run) -> str:
    status_of(run.http.get(f"{API}/readyz"), 200, "API /readyz")
    status_of(run.http.get(f"{WEB}/healthz"), 200, "web /healthz")
    status_of(run.http.get(f"{MAILPIT}/api/v1/info"), 200, "Mailpit API")
    return "API ready (database and Redis), web and Mailpit up"


def step_register(run: Run) -> str:
    run.state["alice"] = run.register_and_login("alice")
    return "US-01: registered a new freelancer and logged in"


def step_client(run: Run) -> str:
    body = {"name": "E2E Client Ltd", "email": run.email("client")}
    created = status_of(
        run.api("POST", "/v1/clients", run.state["alice"], json=body), 201, "client"
    )
    run.state["client_id"] = created["id"]
    return "US-02: created a client"


def step_invoice(run: Run) -> str:
    today = datetime.now(UTC).date()
    body = {
        "client_id": run.state["client_id"],
        "currency": "EUR",
        "issue_date": str(today - timedelta(days=20)),
        "due_date": str(today - timedelta(days=10)),
        "line_items": [
            {"description": "Design work", "quantity": "1.5", "unit_price_cents": 10000},
            {"description": "Hosting", "quantity": "1", "unit_price_cents": 630},
        ],
    }
    invoice = status_of(
        run.api("POST", "/v1/invoices", run.state["alice"], json=body), 201, "create invoice"
    )
    expect(invoice["status"] == "draft", f"status {invoice['status']}, expected draft")
    expect(invoice["total_cents"] == 15630, f"total {invoice['total_cents']}, expected 15630")
    expect(re.fullmatch(r"INV-\d{4}-0001", invoice["number"]) is not None, "invoice number")
    run.state.update(invoice_id=invoice["id"], number=invoice["number"])
    return (
        f"US-03: created {invoice['number']}, due 10 days ago, "
        "1.5 x 100.00 + 1 x 6.30 EUR = 15630 cents"
    )


def step_send(run: Run) -> str:
    path = f"/v1/invoices/{run.state['invoice_id']}/send"
    sent = status_of(run.api("POST", path, run.state["alice"]), 200, "send")
    expect(sent["status"] == "sent", f"status {sent['status']}, expected sent")
    (message,) = run.wait_for_emails(1)
    expect(run.state["number"] in message["Subject"], "the invoice number is not in the subject")
    detail = status_of(
        run.http.get(f"{MAILPIT}/api/v1/message/{message['ID']}"), 200, "Mailpit message"
    )
    link = TOKEN_IN_LINK.search(detail.get("Text", ""))
    expect(link is not None, "no public link in the email")
    run.state["token"] = link.group(1) if link else ""
    return "US-04: sent; exactly 1 email in Mailpit, with the public link"


def step_public_page(run: Run) -> str:
    token = run.state["token"]
    public = status_of(run.http.get(f"{API}/v1/public/invoices/{token}"), 200, "public view")
    expect(public["number"] == run.state["number"], "public view shows another invoice")
    expect("@" not in str(public), "the public view contains an email address")
    page = run.http.get(f"{WEB}/i/{token}")
    expect(page.status_code == 200, f"web /i/<token>: HTTP {page.status_code}")
    expect(run.state["number"] in page.text, "the web page does not show the invoice number")
    other = secrets.token_urlsafe(32)
    status_of(run.http.get(f"{API}/v1/public/invoices/{other}"), 404, "unknown token (API)")
    expect(run.http.get(f"{WEB}/i/{other}").status_code == 404, "unknown token (web): not 404")
    return "US-05: public link opens without login (API and web); an unknown token is 404"


def step_tenant_scoping(run: Run) -> str:
    bob = run.register_and_login("bob")
    path = f"/v1/invoices/{run.state['invoice_id']}"
    status_of(run.api("GET", path, bob), 404, "Bob reads Alice's invoice")
    expect(status_of(run.api("GET", "/v1/invoices", bob), 200, "Bob's list") == [], "Bob's list")
    return "FR-02: a second user gets 404 for the invoice and an empty list"


def step_scheduler(run: Run) -> str:
    run_scheduler_once()
    status = run.invoice()["status"]
    expect(status == "overdue", f"invoice is {status}, expected overdue")
    messages = run.wait_for_emails(2)
    expect(messages[-1]["Subject"].startswith("Overdue:"), "the reminder is not the overdue one")
    reminders = run.reminder_statuses()
    expect(reminders == {"cancelled": 3, "sent": 1}, f"reminders {reminders}")
    return (
        "P1-AC-02, US-06: scheduler run once -> overdue, exactly 1 reminder email "
        "(2 in total); latest-only rule: 1 sent, 3 cancelled"
    )


def step_scheduler_again(run: Run) -> str:
    run_scheduler_once()
    run.wait_for_emails(2)
    return "FR-09: scheduler run again -> still 2 emails, no duplicate"


def step_dashboard_open(run: Run) -> str:
    board = run.dashboard()
    outstanding = [
        (line["currency"], line["total_cents"], line["invoices"]) for line in board["outstanding"]
    ]
    expect(outstanding == [("EUR", 15630, 1)], f"outstanding {outstanding}")
    expect(board["overdue_count"] == 1, f"overdue_count {board['overdue_count']}")
    expect(board["reminders_sent"] == 1, f"reminders_sent {board['reminders_sent']}")
    return "US-08: dashboard shows 15630 EUR outstanding (1 invoice), 1 overdue, 1 reminder sent"


def step_mark_paid(run: Run) -> str:
    path = f"/v1/invoices/{run.state['invoice_id']}/mark-paid"
    paid = status_of(run.api("POST", path, run.state["alice"]), 200, "mark paid")
    expect(paid["status"] == "paid", f"status {paid['status']}, expected paid")
    reminders = run.reminder_statuses()
    expect(not {"pending", "queued"} & reminders.keys(), f"reminders {reminders}")
    return "US-07, FR-10: marked paid; no reminder left pending or queued"


def step_dashboard_paid(run: Run) -> str:
    board = run.dashboard()
    expect(board["outstanding"] == [], f"outstanding {board['outstanding']}")
    expect(board["overdue_count"] == 0, f"overdue_count {board['overdue_count']}")
    expect(board["reminders_sent"] == 1, f"reminders_sent {board['reminders_sent']}")
    return "US-08: dashboard shows nothing outstanding, 0 overdue, 1 reminder sent"


def step_send_twice(run: Run) -> str:
    path = f"/v1/invoices/{run.state['invoice_id']}/send"
    status_of(run.api("POST", path, run.state["alice"]), 409, "send a paid invoice")
    run_scheduler_once()
    run.wait_for_emails(2)
    return "FR-05: sending a paid invoice is 409; a third scheduler run sends nothing"


STEPS: list[Callable[[Run], str]] = [
    step_stack_is_up,
    step_register,
    step_client,
    step_invoice,
    step_send,
    step_public_page,
    step_tenant_scoping,
    step_scheduler,
    step_scheduler_again,
    step_dashboard_open,
    step_mark_paid,
    step_dashboard_paid,
    step_send_twice,
]


def main() -> int:
    run = Run()
    started = time.monotonic()
    print(f"PayNudge Phase 1 end-to-end smoke check, run {run.run_id}")
    print(
        f"started {datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}; API {API}, web {WEB}, Mailpit {MAILPIT}"
    )
    print(f"fake data only: {run.email('alice')}, {run.email('bob')}, {run.email('client')}")
    print()
    passed = 0
    for number, step in enumerate(STEPS, start=1):
        try:
            detail = step(run)
        except (CheckFailed, httpx.HTTPError, KeyError, ValueError) as error:
            reason = str(error) if isinstance(error, CheckFailed) else type(error).__name__
            print(f"FAIL  {number:02d}  {step.__name__.removeprefix('step_')}: {reason}")
            break
        passed += 1
        print(f"PASS  {number:02d}  {detail}")
    print()
    elapsed = time.monotonic() - started
    verdict = "PASSED" if passed == len(STEPS) else "FAILED"
    print(f"{verdict}: {passed} of {len(STEPS)} steps passed in {elapsed:.0f} s")
    run.http.close()
    return 0 if verdict == "PASSED" else 1


if __name__ == "__main__":
    sys.exit(main())
