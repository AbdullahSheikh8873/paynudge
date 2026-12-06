# 0012. Invoice pages: typed prices become minor units in the web server, and the public page is locked down

- Status: Accepted (proposed in PR 8; the five decisions were approved and PR 8 was merged)
- Date: 2026-12-05

## Context
PR 8 adds the invoice list, form and detail pages, the dashboard and the client's public invoice
page (spec Phase 1 task 3; US-03, US-04, US-05, US-07, US-08, US-09). Two points need a decision.

1. **Typed prices.** The API takes unit prices as integer minor units (`unit_price_cents`, FR-04,
   ADR 0007) and refuses floats. A person types "12.50". Turning that into 1250 needs the
   currency's number of decimals: 2 for EUR, 0 for JPY, 3 for KWD. The API holds that table
   (`currencies.py`, ISO 4217 List One) but has no endpoint for it, and section 3.6 of the
   specification lists none.
2. **The public page** at `/i/<token>` is opened by a client with no account. The 256-bit token in
   the URL is the only key (FR-06), so the URL must not leak and the page must not open a way
   into the app.

## Options considered
For typed prices:
1. **A price field in minor units** ("1250" for 12.50 EUR) — no conversion, but easy to get wrong
   by a factor of 100.
2. **A new API endpoint `GET /v1/currencies`** — one source of truth, but it adds to the API
   surface of section 3.6 for a static list.
3. **Ask the browser's `Intl.NumberFormat` for the decimals** — no copy, but `Intl` follows CLDR,
   which differs from ISO 4217 for some currencies (CLDR gives IQD 0 decimals; ISO gives 3).
4. **A copy of the table in the web app, checked against the API's by a test** — no new
   endpoint, ISO 4217 as the source; the risk is the two copies drifting apart.

## Decision
**Option 4.** `apps/web/src/lib/currencies.ts` is a copy of `currencies.py` (155 currencies, the
same publication date). `currencies.test.ts` parses the Python file and fails if any code or
number of decimals differs. The `web-check` image gets that one file through a named build
context (`additional_contexts: api`, the same mechanism as the worker image), so `make test`
runs the check. The runtime image does not use it.

The conversion (`parseAmount`, unit-tested) is exact string and integer arithmetic, no floats:
- only digits and one dot are accepted. A comma is refused, not guessed, because "12,50" means
  12.50 in much of Europe and 1250 in the UK;
- more decimals than the currency has ("12.345" EUR, "12.5" JPY) are refused, not rounded;
- the result may not exceed the API's maximum unit price (10^12 minor units).

Quantities go to the API as strings ("1.5"), as ADR 0007 requires. Line amounts and the total are
calculated only by the API, so the page never shows a total the API did not compute.

For the public page:
- `proxy.ts` lets `/i/*` through without a login. The page calls the API without a token.
- The token is checked for shape (URL-safe base64, 16 to 128 characters) before any API call;
  anything else is the 404 page.
- `next.config.ts` sends `Referrer-Policy: no-referrer` and `X-Robots-Tag: noindex, nofollow` for
  `/i/*`, the same as the API's public view (`apps/api/src/paynudge/api/routes/public.py`), and the page adds the matching `<meta>`
  tags. The page is rendered per request, so Next.js sends `Cache-Control: no-store`.
- It shows only what the API's public view returns: no ids, no email addresses. It has its own
  layout and 404 page, with no navigation and no link into the app.
- The API call is logged by its route template `/v1/public/invoices/{token}`, never the token.

## Consequences
- When ISO publishes an amendment, both files must change together; the test makes a one-sided
  change fail `make test`.
- People who write decimal commas must type a dot; the hint under the form and the error message
  say so.
- The dashboard is now the home page (`/`), and login and registration land there.
- The freelancer cannot see or copy the public link in the app; the client gets it by email only.
  Adding it to the invoice page would need the API to return the token to its owner.
- `confirm()` guards Send and Mark paid, which cannot be undone. Pause and Resume have no dialog.
