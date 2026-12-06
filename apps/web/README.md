# PayNudge web

Next.js (App Router, TypeScript) front end. It runs in the `web` container of the local stack;
start it from the repository root with `make up` and open <http://localhost:3000>.

- `src/proxy.ts` — before each page: renews an expired access token, or redirects to `/login`.
- `src/app/actions/auth.ts` — register, log in, log out (Server Actions that set the cookies).
- `src/app/(app)/page.tsx` — the dashboard, the home page after login.
- `src/app/(app)/clients/` — client list, form and archive.
- `src/app/(app)/invoices/` — invoice list with a status filter, the new-invoice form, and the
  invoice page with Send, Mark paid, Pause and Resume.
- `src/app/i/[token]/` — the client's public invoice page: no login, no navigation, `noindex`
  and `no-referrer` (ADR 0012).
- `src/lib/api-client.ts` — the only code that calls the API (`API_URL`, server side only).
- `src/lib/client-ip.ts` — the browser's address from `X-Forwarded-For`, passed to the API on
  login and registration so its rate limits count each browser (ADR 0013).
- `src/lib/money.ts`, `src/lib/invoice-form.ts` — typed prices to integer minor units, and the
  invoice form to the API's request body. `src/lib/currencies.ts` is a copy of the API's ISO 4217
  table; `currencies.test.ts` fails if the two differ.
- `src/lib/*.test.ts` — unit tests, run by Node.js's built-in test runner.

Checks, from the repository root (no Node.js needed on the host):

```bash
make test   # includes `npm test` in the web-check container
make lint   # includes ESLint and `tsc --noEmit`
```

Configuration (environment variables, read on the server only):

| Variable | Meaning |
|---|---|
| `API_URL` | Address of the API, for example `http://api:8000` |
| `COOKIE_SECURE` | `false` only for local HTTP; anything else sends cookies over HTTPS only |
| `SERVICE_NAME` | The `service` field of the JSON logs (default `web`) |

Design and security decisions: [ADR 0011](../../docs/adr/0011-web-front-end-and-session-cookies.md)
(cookies, proxy, forms) and [ADR 0012](../../docs/adr/0012-invoice-pages-money-input-and-public-page.md)
(money input, public invoice page).
