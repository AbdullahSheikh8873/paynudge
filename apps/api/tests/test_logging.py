"""JSON logs with request ids, and no secrets in log lines (SEC-14)."""

import io
import json
import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from paynudge.logs import REDACTED, JsonFormatter, configure_logging, request_id_var


@pytest.fixture
def captured() -> Iterator[io.StringIO]:
    """Capture what the ``paynudge`` loggers write, formatted exactly as in production."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter("api"))
    logger = logging.getLogger("paynudge")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield stream
    logger.removeHandler(handler)


def lines(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_log_line_is_json_with_required_fields(captured: io.StringIO) -> None:
    logging.getLogger("paynudge.test").info("hello", extra={"invoice_count": 3})
    [entry] = lines(captured)
    assert {"timestamp", "level", "service", "request_id", "message"} <= entry.keys()
    assert entry["level"] == "INFO"
    assert entry["service"] == "api"
    assert entry["message"] == "hello"
    assert entry["invoice_count"] == 3


@pytest.mark.parametrize(
    "key",
    ["password", "password_hash", "access_token", "refresh_token", "authorization", "email_body"],
)
def test_sensitive_extra_fields_are_redacted(captured: io.StringIO, key: str) -> None:
    logging.getLogger("paynudge.test").info("event", extra={key: "do-not-print-me"})
    output = captured.getvalue()
    assert "do-not-print-me" not in output
    assert lines(captured)[0][key] == REDACTED


def test_exceptions_are_logged_as_one_json_line(captured: io.StringIO) -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        logging.getLogger("paynudge.test").exception("failed")
    [entry] = lines(captured)
    assert "ValueError: boom" in str(entry["exception"])


def test_request_id_is_generated_and_returned(client: TestClient, captured: io.StringIO) -> None:
    response = client.get("/healthz")
    request_id = response.headers["X-Request-ID"]
    assert len(request_id) == 32
    access = [e for e in lines(captured) if e["message"] == "request handled"]
    assert access[-1]["request_id"] == request_id
    assert access[-1]["route"] == "/healthz"
    assert access[-1]["status"] == 200
    assert request_id_var.get() is None  # reset after the request


def test_valid_incoming_request_id_is_kept(client: TestClient) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "trace-abc.123"})
    assert response.headers["X-Request-ID"] == "trace-abc.123"


def test_unsafe_incoming_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "bad id\nwith newline"})
    assert response.headers["X-Request-ID"] != "bad id\nwith newline"
    assert len(response.headers["X-Request-ID"]) == 32


def test_configure_logging_routes_uvicorn_logs_through_json_handler() -> None:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        configure_logging("api", "WARNING")
        assert len(root.handlers) == 1
        assert isinstance(root.handlers[0].formatter, JsonFormatter)
        assert root.level == logging.WARNING
        assert logging.getLogger("uvicorn.error").propagate is True
        assert logging.getLogger("uvicorn.access").disabled is True
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
