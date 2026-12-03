# 0004. Prometheus metrics are served on a separate internal port

- Status: Accepted
- Date: 2026-12-03

## Context
FR-13: the API must expose `GET /metrics` in Prometheus format, and it must not be reachable
from the public internet. In production, Caddy will forward public HTTPS traffic to the API.

## Options considered
1. **`/metrics` on the main API port, blocked by a Caddy rule** — one port, but protection then
   depends on a proxy rule being present and correct; a typo or a new route that bypasses Caddy
   exposes it.
2. **`/metrics` on its own port (9100), which is never published or proxied** — the main API has
   no `/metrics` route at all, so there is nothing for a proxy mistake to expose.

## Decision
Option 2. `prometheus_client.start_http_server` serves the metrics on `METRICS_PORT` (default
9100) from a background thread started in the FastAPI lifespan. Docker Compose publishes only
port 8000, and only on `127.0.0.1` locally. HTTP metrics are labelled with the route template
(`/v1/invoices/{id}`), never the raw path, so ids and public tokens never become label values.

## Consequences
- `curl localhost:9100/metrics` from the host fails; from inside the Compose network (or a future
  Prometheus container on the same network) it works. A test asserts that `GET /metrics` on the
  API port returns 404.
- The API runs as a single Uvicorn process. If it ever runs several worker processes, the
  metrics need `prometheus_client` multiprocess mode.
