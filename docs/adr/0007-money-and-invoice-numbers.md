# 0007. Money in integer minor units, per-line rounding, and locked invoice numbering

- Status: Accepted
- Date: 2026-12-04

## Context
FR-04: amounts are integer minor units with an ISO 4217 code, never floats. FR-03: invoice
numbers are unique per user and sequential (`INV-2026-0007`). The specification does not say
how to round `quantity × unit price` when the quantity has decimals (1.5 hours), which
currency list to accept, or how to keep numbers sequential when two requests arrive together.

## Decisions

**1. Types.** Amounts are `BIGINT` minor units (`total_cents`, `unit_price_cents`); quantities
are `NUMERIC(12,3)`; in Python they are `int` and `Decimal`. A test asserts the schema has no
`real` or `double precision` column. The API rejects a JSON float or a string for an amount
(`10.5`, `"1050"` → 422) and a JSON float for a quantity (must be sent as `"1.5"`), because a
JSON float has already lost precision before the server sees it.

**2. Rounding.** Each line amount is rounded **half-up to a whole minor unit**, and the invoice
total is the exact integer **sum of the rounded lines**. So the lines printed on an invoice
always add up to its total (3 × 0.333 h × 1.00 = 0.33 + 0.33 + 0.33 = 0.99, not 1.00). The total
is always computed by the server; a client cannot send one.

**3. "Cents" means minor units.** The column names follow the spec (`*_cents`), but the unit is
the currency's minor unit: 1/100 for EUR, 1 for JPY, 1/1000 for KWD. The API returns
`minor_units` (the exponent) with every invoice so the web app formats amounts correctly.

**4. Currency list.** Only the 155 circulating currencies of the official ISO 4217 List One
(published by SIX on 2026-09-17) are accepted; funds, precious metals, testing (`XTS`) and
"no currency" (`XXX`) codes are rejected. `paynudge/currencies.py` is generated from that list
and records its publication date. No conversion between currencies is done (out of scope).

**5. Numbering.** Per user and per calendar year of the issue date, starting at 0001, padded to
four digits (it continues as 10000 after 9999). To make two simultaneous creations safe, the
request locks the user's row with `SELECT ... FOR UPDATE` before reading the highest number, so
the second request waits and then gets the next number; `UNIQUE (user_id, number)` is the
backstop. A test holds the lock in one transaction and shows that a second one waits. Drafts
get their number when created; invoices are never deleted, so the sequence has no gaps.

## Options rejected
- Floats or `NUMERIC` money columns rounded at display time — the exact error FR-04 forbids.
- Rounding only the total (sum of exact line values) — the printed lines would not add up.
- A PostgreSQL `SEQUENCE` per user and year — many sequences to manage and not transactional
  (a rolled-back insert would leave a gap).
- Accepting any three letters as a currency — `ABC` would be stored and shown to a client.

## Consequences
- Every amount in the code base is an `int`; a reviewer can grep for `float` to check.
- Invoice creation is serialised per user; at the scale of a freelancer this costs nothing.
- When ISO publishes an amendment, the currency list must be regenerated (noted in
  `docs/versions.md`).
