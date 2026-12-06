# 0013. Rate limits see the browser's address: X-Forwarded-For trusted only from the web container

- Status: Proposed (PR 9)
- Date: 2026-12-06

## Context
The API limits failed logins and registrations per client address (SEC-13): 5 failures per
minute per (address, email), 20 failures per minute per address, 10 registrations per
10 minutes per address. Since PR 7 every browser reaches the API through the `web` container
(ADR 0011), so the API saw one address for everybody. Twenty failed logins by anyone, for any
email, blocked every login for a minute, and ten registrations blocked everyone's.

The fix needs the browser's address, and a way for the API to tell a real one from an invented
one. Two facts shape it:
- Next.js 16.5.0 puts the connection's address into `x-forwarded-for` only when the request has
  none (`req.headers['x-forwarded-for'] ??= socket.remoteAddress` in `base-server.js`). A header
  the browser sends itself is kept. The value is therefore reliable only when a proxy in front of
  the web server replaces it. Caddy 2 does that by default: without `trusted_proxies` it drops a
  client's `X-Forwarded-For` and writes the connection's address.
- In Phase 4, Caddy also sends `/api/*` straight to the API (spec Phase 4, task 3).

## Options considered
How the API recognises the web container:
1. **Trust the whole Compose subnet** — no fixed address, but requests from this machine to the
   published port 8000 also arrive from the subnet's gateway, so anyone on the machine could
   choose their address.
2. **A shared secret header between web and API** — no fixed address, but one more secret to
   generate, store in SSM Parameter Store and rotate.
3. **A fixed address for the web container, the only one trusted** — a few lines of Compose; the
   subnet could clash with another Docker network on the machine.

Where the header is read:
1. **uvicorn's command-line flags** (`--forwarded-allow-ips`) — no code, but pytest cannot test
   them, because the test client does not go through uvicorn's server.
2. **uvicorn's `ProxyHeadersMiddleware`, added in `create_app` from a setting** — the same
   maintained code, configured by an environment variable (FR-15) and tested with pytest.
3. **Our own parsing in `client_ip()`** — small, but parsing a list of proxies is easy to get
   wrong.

## Decision
Option 3 for recognising the web container, and option 2 for reading the header.
- **Compose.** The default network has the fixed subnet `10.89.0.0/24`; Docker hands out
  addresses only from `10.89.0.128/25`, and `web` has the fixed address `10.89.0.10`.
- **API.** New setting `TRUSTED_PROXY_IPS`: a comma-separated list of addresses or networks,
  empty by default (trust nobody), checked at start-up so a typo stops the API. Locally it is
  `10.89.0.10`. When it is set, `create_app` adds `ProxyHeadersMiddleware`: a request from a listed
  address gets the right-most `X-Forwarded-For` entry that is not itself a listed address as its
  client address; from any other sender the header is ignored. uvicorn runs with
  `--no-proxy-headers`, so this is the only place the header is read.
- **Web.** For login and registration only, `browserAddress()` takes the last `X-Forwarded-For`
  entry, keeps it only if it is a plain IP address, and sends it to the API as `X-Forwarded-For`.
  It is never logged. Without a usable value nothing is sent, and the API counts the web
  container's own address, as before.
- **Limits.** Unchanged in number: per (address, email), per address, and registrations per
  address. No per-email limit across all addresses (see Consequences).

## Consequences
- One browser's failed logins or registrations no longer block other people
  (`tests/test_client_address.py`).
- **Locally a browser can claim any address**, because nothing in front of the web server
  replaces the header and Next.js keeps what the browser sends. Only this machine can reach
  port 3000 (it is published on 127.0.0.1), so only the developer can do it.
- **Phase 4 requirements:** Caddy must keep its default (no `trusted_proxies`), so it overwrites
  any `X-Forwarded-For` a browser sends; `web` must not be reachable except through Caddy; and
  because Caddy sends `/api/*` straight to the API, the production `TRUSTED_PROXY_IPS` must list
  both `web` and Caddy, each with a fixed address.
- **No per-email limit across addresses.** Someone with many addresses can still try passwords
  against one account at 5 per minute per address. A per-email limit would stop that, but would
  let anyone who knows an email address lock that account. Argon2id hashing and the 10-character
  minimum already make each guess slow and unlikely to succeed; revisit if the logs show it.
- If `10.89.0.0/24` clashes with another Docker network on a developer's machine, `make up`
  fails with Docker's "pool overlaps" error; the subnet is then changed in one place in the
  Compose file, plus `TRUSTED_PROXY_IPS`.
- Requests from this machine to `http://localhost:8000` (Swagger) come from the network gateway
  (`10.89.0.128`), which is not trusted, so their header is ignored.
