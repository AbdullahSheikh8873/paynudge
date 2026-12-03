# 0006. Refresh tokens are stateless JWTs and cannot be revoked early

- Status: Accepted
- Date: 2026-12-03

## Context
FR-01 requires a short-lived JWT access token (15 minutes) plus a refresh token. The data model
in spec Section 3.5 has no table for sessions or refresh tokens, and the specification says to
pick the simplest option that satisfies the requirements and record it. The web front end
(PR 7) will keep both tokens in `httpOnly` cookies set by the Next.js server, so browser
JavaScript never sees them.

## Options considered
1. **Stateless refresh JWT** — signed like the access token, marked `"type": "refresh"`, valid
   for 7 days. Nothing is stored on the server. No extra table, no extra moving parts.
2. **Refresh tokens stored in PostgreSQL** (hashed, rotated on every use, with reuse
   detection) — supports logout everywhere and revocation, but needs a table that is not in the
   specification, plus clean-up of expired rows.
3. **Stateless tokens plus a Redis deny-list** — revocation without a table, but a second
   source of truth that is lost if Redis loses its data.

## Decision
Option 1.
- Access token: 15 minutes. Refresh token: 7 days (`REFRESH_TOKEN_DAYS`).
- Both are HS256-signed with `JWT_SECRET`. The algorithm list is fixed, so `"alg": "none"` and
  algorithm-switching tokens are rejected (tested).
- `POST /v1/auth/refresh` returns a **new access token only**. The refresh token is not renewed,
  so every session ends at most 7 days after login and the user must enter the password again.
- On every refresh the user row must still exist, so a deleted account cannot keep refreshing.

## Consequences — known limitation
**A refresh token cannot be revoked before it expires.** Concretely:
- If a refresh token is stolen, the thief can get new access tokens for up to 7 days.
- "Log out" only deletes the cookies in that browser; a copied token still works elsewhere.
- Changing a password does not end existing sessions.

Mitigations in place: access tokens live only 15 minutes; tokens are kept in `httpOnly`,
`Secure`, `SameSite` cookies (PR 7), out of reach of page scripts; tokens never appear in logs
(tested). **Emergency revocation:** rotating `JWT_SECRET` invalidates every token for every user
at once (locally: change it in `deploy/local/.env`; in production: update the SSM parameter and
redeploy, to be documented in the `rotate-secret` runbook listed in spec Section 7).

What production would do instead: Option 2, or a `token_version` column on `users` that is
included in each token and incremented on logout or password change.
