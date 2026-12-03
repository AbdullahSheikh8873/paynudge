"""Prometheus metrics (FR-13).

The metrics are served by a small separate HTTP server on ``METRICS_PORT``. That port is never
published by Docker Compose and never proxied by Caddy, so /metrics cannot be reached from the
public internet (docs/adr/0004-metrics-on-internal-port.md).
"""

from threading import Thread
from wsgiref.simple_server import WSGIServer

from prometheus_client import Counter, Histogram, start_http_server

HTTP_REQUESTS = Counter(
    "paynudge_http_requests_total",
    "HTTP requests handled by the API.",
    ["method", "route", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "paynudge_http_request_duration_seconds",
    "Time spent handling an HTTP request.",
    ["method", "route"],
)


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    HTTP_REQUESTS.labels(method=method, route=route, status=str(status)).inc()
    HTTP_REQUEST_DURATION.labels(method=method, route=route).observe(seconds)


def start_metrics_server(port: int, addr: str = "0.0.0.0") -> tuple[WSGIServer, Thread]:  # noqa: S104  # internal port, never published
    return start_http_server(port, addr=addr)
