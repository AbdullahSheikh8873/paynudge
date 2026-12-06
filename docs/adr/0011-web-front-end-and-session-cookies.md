# 0011. The web front end keeps the login tokens in httpOnly cookies on the Next.js server

- Status: Accepted (proposed in PR 7; the token storage was approved as Q5 of the Phase 1 plan)
- Date: 2026-12-04

## Context
The API returns a 15-minute access token and a 7-day refresh token (FR-01, ADR 0006). The web
front end (spec Phase 1 task 3) must keep them somewhere and send the access token with every
API call. Wherever a browser script can read a token, a cross-site scripting (XSS) bug can
copy it. The examiner will also ask how the front end defends against cross-site request
forgery (CSRF) and open redirects.

## Options considered
1. **Bearer token in `localStorage`, the browser calls the API directly** — simplest, but any
   script on the page can read the token, and the API would need CORS.
2. **httpOnly cookies set by the Next.js server; the browser only talks to Next.js** — tokens
   are out of reach of page scripts; the API is called server-to-server over the Compose network
   (later the Docker network on EC2), so no CORS and no public API calls from browsers.
3. **A server-side session store (Redis) with an opaque session id cookie** — strongest, but a
   second session system next to the JWTs the API already issues.

## Decision
Option 2.
- **Cookies.** `pn_access` and `pn_refresh`: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure`
  unless `COOKIE_SECURE=false` (set only in the local Compose file, which serves plain HTTP).
  Each cookie's `Max-Age` is its token's `exp` minus 30 seconds, so a token sent is never
  expired. Only the Next.js server reads them.
- **Forms are Server Actions** (React's `useActionState`). Next.js accepts a Server Action only
  as a `POST` whose `Origin` matches the `Host`, and the cookies are `SameSite=Lax`; together
  these stop CSRF without a token library. The forms also work before JavaScript has loaded.
- **`src/proxy.ts`** (called "middleware" before Next.js 16) runs before each page. Without an
  access cookie but with a refresh cookie, it calls `POST /v1/auth/refresh`, sets the new access
  cookie and passes it on to the page being rendered, so the 15-minute expiry is invisible. With
  neither, it redirects to `/login?next=<page>`. A refresh token the API refuses (401) is
  deleted; on any other failure (API down) it is kept, so a session survives a short outage.
- **The proxy is a convenience, not the security check.** Every page and every Server Action
  calls the API with the token, and the API checks it and scopes the query to the user (FR-02).
  Next.js's own guide says not to rely on the proxy alone.
- **Open redirects.** `next` is accepted only if it is a path on this site: it must start with
  one `/`, and may not contain `\` or control characters (`safeNextPath`, unit-tested).
- **Errors.** 401 from the API sends the user to `/login`; 404 shows the 404 page (another
  user's id looks exactly like a missing one); a validation error (422) is shown next to the
  field; anything else shows a generic message, with details only in the server log.
- **Logs.** The web server writes the same JSON fields as the API and sends an `X-Request-ID`
  with each API call, so one id links the two log lines. It logs the route template
  (`/v1/clients/{id}`), never the filled-in path, a token or a password (tested).

## Consequences
- An XSS bug can still *act* as the user while the page is open, but it cannot steal a token
  to use elsewhere.
- **Login rate limits see the web container's address.** The API's per-IP limits (SEC-13:
  20 failed logins per minute, 10 registrations per 10 minutes) now count every browser
  together, because every request reaches the API from the `web` container. The per-account
  limit (5 failures per minute per IP and email) still protects each account. Decided in PR 9
  (ADR 0013): the web server passes the browser's address in `X-Forwarded-For` on login and
  registration, and the API believes it only from the `web` container's fixed address
  (`TRUSTED_PROXY_IPS`, uvicorn's `ProxyHeadersMiddleware` in the app), with no new library.
- "Log out" deletes the cookies in that browser only; a copied refresh token stays valid until
  it expires (the limitation already accepted in ADR 0006).
- Next.js prints its start-up banner and unexpected server errors as plain text, not JSON.
  They contain no tokens; the error page shows only a digest that matches the server log line.
- The browser never needs the API's address, so in production Caddy can keep the API off the
  public internet entirely, or expose only what PR 8's public invoice page needs.
