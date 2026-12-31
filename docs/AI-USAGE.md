# AI usage log

Every significant AI-assisted task is logged here on the same day (spec Section 8, template 12.3).

## 2026-12-03 — Phase 0 repository foundations

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: read `CLAUDE.md` and the spec, list the Phase 0 acceptance criteria, propose a
  plan, then create the repository skeleton, pinned pre-commit hooks, version register, ADR 0001,
  the manual AWS setup runbook and the tool-version evidence on branch `chore/phase-0-foundations`.
- What I accepted: the skeleton layout, MIT licence, `.editorconfig`, the pre-commit hook set
  pinned by commit SHA, installing Node.js 26.14.0 LTS and Gitleaks 8.30.1 from checksum-verified
  release archives, and recording the WSL toolchain choice as ADR 0001.
- What I rejected and why: the agent's assumption that the GitHub repository still had to be
  created and the first commit pushed to `main` — the repository already existed with branch
  protection on, so all work moved to a branch and a pull request.
- What I verified myself (by hand, in the AWS and GitHub consoles and WSL):
  - Chose the Singapore region (`ap-southeast-1`), as my instructor asked.
  - Enabled MFA on the root user and on my IAM user, and confirmed the root user has no access keys.
  - Deleted an old inactive access key from my IAM user.
  - Created a 20 USD monthly budget with 4 alerts (50%, 80%, 100% actual, 100% forecast).
  - Set up a Cost Anomaly Detection subscription with a 5 USD threshold.
  - Turned on S3 Block Public Access for the whole account.
  - Checked my credits: about 154 USD available, expiring in May 2027.
  - Checked all regions and found no running instances or volumes, and no NAT gateways,
    Elastic IPs or VPC endpoints in Singapore.
  - Found my GitHub branch ruleset was Disabled and changed it to Active.
  - Installed Docker Compose 2.40.3 in WSL.

## 2026-12-03 — Phase 1 plan and PR 1 (API skeleton and containers)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: read the Phase 1 section, data model, API, reminder flow, FR-01..15 and
  NFR-01..10; split Phase 1 into nine one-day pull requests and list open questions; then build
  PR 1 only (branch `chore/p1-api-skeleton`): FastAPI skeleton with `/healthz`, `/readyz` and
  `/metrics`, JSON logging, Alembic baseline, multi-stage non-root Dockerfile, local Compose stack
  with a one-shot migrations container, Makefile, tests against real PostgreSQL and Redis.
- What I accepted: the nine-PR plan and all recommended answers (uv for locking, a separate worker
  image, httpOnly cookies, generated local secrets, metrics on an internal port, start on
  4 December); ADRs 0002–0005.
- What I rejected and why: switching the test client from `httpx` to `httpx2` after Starlette's
  deprecation warning — tests pass with `httpx`, and a new library is not worth it until the
  warning turns into a failure. Kept `httpx` for now.
- What I verified myself: ran every "check it yourself" command in the PR 1 description
  (`make up`, `/healthz`, `/readyz` with Postgres stopped, metrics port not reachable from the
  host, non-root user, JSON logs, `make test`, `make lint`, `make config`, `gitleaks detect`);
  all passed. Reviewed and merged PR 1.
- Problems the agent found and fixed during the work: uvicorn's access log printed raw URLs
  (would leak public invoice tokens later), so it is now disabled in favour of the middleware's
  own access line that logs only the route template.

## 2026-12-03 — Phase 1 PR 2 (authentication)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 2 only (branch `feat/p1-auth`): `users` table with a case-insensitive
  email, register / login / refresh endpoints, Argon2id password hashing, 15-minute access and
  7-day refresh JWTs, a `current_user` dependency, Redis-based rate limiting of login and
  registration, and an ADR on the refresh-token revocation limitation; then open the PR and stop.
- What I accepted: the PR as proposed, including ADR 0006 (refresh tokens cannot be revoked
  early); reviewed and merged PR 2.
- What I rejected and why: nothing.
- What I verified myself: ran every "check it yourself" command in the PR 2 description; all
  passed. Registered and logged in through Swagger (`/docs`), and confirmed that the 6th wrong
  login in a row was answered with 429.
- Design points the agent added beyond the plan (for review): unknown emails still cost one
  Argon2 verification so response time does not reveal registered emails; validation errors no
  longer echo the rejected value (so a rejected password is never sent back); login fails
  closed with 503 if Redis is down; weak or outdated password hashes are upgraded at login;
  an `alembic check` test fails if a model changes without a migration.

## 2026-12-03 — Phase 1 PR 3 (clients)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 3 only (branch `feat/p1-clients`): `clients` table with the
  `(user_id, archived_at)` index, create / list / get / edit / archive endpoints, a shared
  tenant-scoping helper that returns 404 for another user's object, and tests with two users;
  then open the PR and stop.
- What I accepted: the PR as proposed, including no pagination of the client list and client
  emails that are not unique per user; reviewed and merged PR 3.
- What I rejected and why: nothing.
- What I verified myself: ran every "check it yourself" command in the PR 3 description; all
  passed. Registered two users (Alice and Bob) through Swagger (`/docs`): Bob got 404 when he
  requested Alice's client by id, and his own client list was empty.

## 2026-12-04 — Phase 1 PR 4 (invoices, money in integer cents)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 4 only (branch `feat/p1-invoices`): `invoices` and `line_items`
  tables with money in integer minor units plus an ISO 4217 code, per-user sequential invoice
  numbers, the FR-05 status machine as tested code, tenant-scoped create / list / get / edit-draft
  endpoints, and an ADR on money and numbering; then open the PR and stop.
- What I accepted: the PR as proposed; reviewed and merged PR 4.
- What I rejected and why: nothing.
- What I verified myself: ran every "check it yourself" command in the PR 4 description; all
  passed. Checked that the example invoice totals 15630 cents, that a decimal amount is refused
  with 422, and that Bob got 404 on Alice's invoice and an empty invoice list.
- Design points the agent added beyond the plan (for review): line amounts are rounded half-up
  per line and the total is the sum of the rounded lines; quantities must be sent as JSON
  strings (`"1.5"`) and amounts as JSON integers, floats are refused with 422; only the 155
  circulating ISO 4217 currencies are accepted, generated from the official SIX list; responses
  include `minor_units` so JPY (0) and KWD (3) display correctly; creating an invoice for an
  archived client returns 409; the invoice-number lock is proven by a two-transaction test
  (ADR 0007).

## 2026-12-04 — Phase 1 PR 5 (sending invoices and reminders)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 5 only (branch `feat/p1-send-reminders`): the `reminders` table with
  `UNIQUE (invoice_id, kind)`, an email adapter (SMTP to Mailpit, Amazon SES with boto3),
  Mailpit in Compose, `POST /send` with a `secrets.token_urlsafe(32)` public token and four
  reminders, the public invoice view, mark-paid / pause / resume, and `make seed`; then open
  the PR and stop.
- What I accepted: the PR as proposed, including its three decisions: boto3 with the SES API
  (so no SMTP password exists anywhere), the API image at about 259 MB, and Mailpit running as
  `nobody`; reviewed and merged PR 5.
- What I rejected and why: nothing.
- What I verified myself: ran the "check it yourself" commands in the PR 5 description; all
  passed. `make test` gave 225 passed and `make seed` worked. Logged in as the demo user in
  Swagger: sending the draft invoice returned 200 with one email in Mailpit; sending it again
  returned 409 with still one email. The public link opened without logging in and showed no
  ids or email addresses, and a changed token returned 404.
- Design points the agent added beyond the plan (for review): every action locks the invoice
  row, so two simultaneous Send clicks give one email and one 409 (tested with two threads);
  line breaks in email subjects are removed to block header injection; the email has the
  freelancer as `Reply-To`; the public view sets `no-store`, `no-referrer` and `noindex`
  headers and returns no ids or email addresses; Mailpit runs as `nobody` (the image defaults
  to root) and only its web UI is published, on 127.0.0.1; the demo password comes from a
  generated `DEMO_PASSWORD` in `deploy/local/.env`; Phase 3 will not need the
  `SES_SMTP_USER`/`SES_SMTP_PASSWORD` parameters the specification lists (ADR 0008).

## 2026-12-04 — Phase 1 PR 6 (worker and scheduler)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 6 only (branch `feat/p1-worker-scheduler`): the scheduler with
  `FOR UPDATE SKIP LOCKED`, the worker with `SELECT ... FOR UPDATE` on the reminder row, the
  "send only the latest due reminder" rule with its ADR, retries and `failed` after 5 attempts,
  the dashboard endpoint, a worker image and two Compose services; then open the PR and stop.
- What I accepted: the PR as proposed, including its three decisions: the two new columns
  `reminders.queued_at` and `next_attempt_at`, `RPUSH` instead of `LPUSH`, and the documented
  at-least-once limit; reviewed and merged PR 6.
- What I rejected and why: nothing.
- What I verified myself: ran the "check it yourself" commands in the PR 6 description; all
  passed.
- Design points the agent added beyond the plan (for review): two new columns,
  `reminders.queued_at` and `next_attempt_at` (migration 0006), which the 30-minute re-push and
  the retry delay need; `RPUSH` instead of the planned `LPUSH`, so the queue is first in, first
  out; the "latest only" rule also cancels an older reminder that is already queued; the
  reminder text follows the real date when it is sent, not the reminder kind; the worker reads
  but does not lock the invoice, to avoid a deadlock with mark-paid; a heartbeat file is the
  health check of the two port-less containers; a failed Redis push clears `queued_at` so the
  next run retries at once (ADR 0010).

## 2026-12-04 — Phase 1 PR 7 (web shell)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 7 only (branch `feat/p1-web-shell`): a Next.js app in TypeScript with
  `output: "standalone"`, a multi-stage non-root Dockerfile, a `web` Compose service, login,
  register and logout with the tokens in httpOnly cookies set by the Next.js server, the client
  list, form and archive, ESLint in `make lint` and a `package-lock.json`; then open the PR
  and stop.
- What I accepted: the PR as proposed, including ESLint 9.39.5 for now (ESLint 10 is not yet
  supported by `eslint-config-next` 16.5.0), and the fix of the per-IP login rate limit
  (`X-Forwarded-For` trusted only from the `web` container) to be done in PR 9.
- What I rejected and why: nothing.
- What I verified myself: ran the "check it yourself" commands in the PR 7 description; all
  passed. Clicked through register, login, clients and logout in the browser.
- Design points the agent added beyond the plan (for review): ESLint 9.39.5 and TypeScript
  6.0.3 instead of the newest 10.16.0 and 7.0.2, because `eslint-config-next` 16.5.0 does not
  support them yet; forms are Server Actions (Next.js checks their origin, so no CSRF library);
  `proxy.ts` renews the access token silently; the image optimizer is off and `sharp` (19 MB)
  is left out; the runtime stage copies a trimmed Node.js image into `scratch` so npm is really
  gone and the image is about 260 MB instead of about 309 MB; web unit tests use Node.js's
  built-in test runner, so no test library; a "repeat the password" field on registration;
  the per-IP login limits now see the `web` container's address (ADR 0011, fix to decide).

## 2026-12-05 — Phase 1 PR 8 (web invoices, dashboard and public invoice page)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 8 only (branch `feat/p1-web-invoices`): the invoice list and form, the
  invoice page with Send, Mark paid and Pause/Resume, the dashboard and the client's public
  invoice page in the Next.js app; then open the PR and stop.
- What I accepted: the PR as proposed, including all five decisions: the web copy of the ISO 4217
  table kept equal by a test, refusing decimal commas, no "edit draft" page for now (add it in
  PR 9 only if time allows), no public link shown in the app, and the confirm dialogs on Send
  and Mark paid only; reviewed and merged PR 8.
- What I rejected and why: nothing.
- What I verified myself: ran the "check it yourself" commands in the PR 8 description; all
  passed. Clicked through the invoice form, Send with the real confirm dialog (Cancel and OK),
  Pause, Resume, Mark paid, the dashboard and the public invoice page in the browser.
- Design points the agent added beyond the plan (for review): a copy of the API's ISO 4217 table
  in the web app, kept equal by a test that reads `currencies.py` through a named build context
  of the `web-check` image, so typed prices become integer minor units without a new API
  endpoint; prices with a decimal comma or too many decimals are refused, not guessed or
  rounded; the public page `/i/<token>` has its own layout and 404 page, `no-referrer` and
  `noindex` headers and meta tags, and a token shape check before the API call; the dashboard
  is now the home page; no "edit draft" page (the API supports it, the request did not list it);
  the freelancer cannot see the public link in the app (ADR 0012).

## 2026-12-06 — Phase 1 PR 9 (login rate limit fix, end-to-end check, Phase 1 evidence)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: build PR 9 only (branch `feat/p1-e2e-and-evidence`): fix the login rate limit
  that counted every browser as the web container, add a one-command end-to-end smoke check of
  the Phase 1 flow (`make e2e`), check every Phase 1 acceptance criterion and user story against
  the repository and write the table, update this log; then open the PR and stop.
- What I accepted: the plan with all recommended decisions except D8: the browser's address
  passed by the web server in `X-Forwarded-For` on login and registration only; the API trusting
  it only from the web container's fixed address `10.89.0.10` (`TRUSTED_PROXY_IPS`, uvicorn's
  `ProxyHeadersMiddleware` in the app); the three limits kept, no per-email limit; ADR 0013;
  the e2e script in the pinned test image, running `paynudge.scheduler --once` itself; a
  clean-clone `make up`; all three image-size numbers recorded; branch name. For D8 I gave the
  two exact `git grep` checks. Files show them with split quotes (`"ey""J"`, `"gm""ail"`) so they
  do not match themselves; the PR description has the exact text. I accepted all the decisions
  (D1 to D9, E1 and E2) and PR 9 as proposed; reviewed PR 9 (not yet merged when this entry was
  written).
- What I rejected and why: the optional edit-draft page. I left it out to keep PR 9 small, and
  `PATCH /v1/invoices/{id}` already lets a draft be edited through the API.
- What I verified myself: ran the "check it yourself" commands in the PR 9 description
  (`make test`, `make lint`, `make config`, `make e2e`, `gitleaks detect` and both `git grep`
  checks); all passed. Tried registration and login in the browser, including the rate limit
  with a wrong password. Took the three Phase 1 screenshots (dashboard, public invoice page,
  Mailpit inbox) in `docs/evidence/p1/screenshots/`.
- Design points the agent added beyond the plan (for review): Docker hands out addresses only
  from `10.89.0.128/25`, so no other container can take the web container's `10.89.0.10`; a
  `TRUSTED_PROXY_IPS` entry that is not an address stops the API at start-up instead of being
  ignored silently; the e2e also checks the public page through the web app, tenant scoping,
  the reminder rows in the database (1 sent, 3 cancelled) and a third scheduler run after
  payment, and it was shown to fail when the worker is stopped; the rate-limit fix was also
  checked by posting the real login form 21 times; ADR 0012 marked accepted. Found while
  checking: `docker image ls` shows 346 to 347 MB (DISK USAGE) although the unpacked images are
  258 to 261 MB, and the test-only images run as root (`phase1-acceptance.md`).

## 2026-12-07 — Phase 2 plan and PR 1 (pull-request workflow)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: read the Phase 2 section, Sections 9 and 10, the ADRs and the Phase 1 evidence;
  list the Phase 2 acceptance criteria as MUST or SHOULD, split the phase into small pull
  requests, list the decisions with trade-offs and my manual steps; then build PR 1 only (branch
  `ci/p2-pr-workflow`): `pr.yml` with the `lint`, `test` and `build` jobs calling the Makefile,
  workflow hardening, `make check-pins`, actionlint and `make build`; then open the PR and stop.
- What I accepted: the classification (every P2-AC is MUST; Dependabot and the badge are SHOULD
  but done anyway); the six gaps the agent found between the spec and the tools (G1: the PR
  pipeline needs a Trivy image scan for P2-AC-02; G2: Trivy config does not cover Compose;
  G3: linear history versus the merge commits used so far; G4: GitHub Actions cache; G5: Grype
  report-only; G6: a wider `make scan`); decisions D1–D8, D10, D11 (public GHCR packages), D13,
  D15; actionlint and `make check-pins`.
- What I rejected or changed and why: D9 — chose option (a) instead of custom Rego checks for
  Compose: record the gap and rely on review, `docker compose config` and the existing hardening,
  and revisit only if time is left. D12 — accepted linear history, rebase merge only, no bypass
  and 0 approvals, but **not** "require branch up to date"; required checks are added in two
  stages (after PR 1: `lint`, `test`, `build`; after PR 2: the four scan jobs). D14 — `SKIP=gitleaks`
  is allowed for the single drill commit on the drill branch only; if GitHub push protection
  fires, the agent stops and asks.
- What I verified myself: reviewed PR 1 (#11). All three checks, `lint`, `test` and `build`,
  were green on GitHub (first run 1 min 30 s from start to finish). The two `git grep` checks
  (account-ID-like numbers and personal emails; JWTs) printed nothing, `gitleaks` found no leaks,
  and the `.env` filter in "Files changed" matched no files.
- Design points the agent added beyond the plan (for review): `make check-pins` also fails on a
  missing top-level `permissions:` and on `write-all` (both part of P2-AC-04), not only on
  unpinned actions; `make lint` now runs `check-pins` and actionlint first, so the CI `lint` job
  is one command; the settings runbook was created in PR 1 instead of PR 5, because step 1
  (required checks) is needed right after PR 1; the advisories behind SHA pinning are cited by ID
  in ADR 0014 (GHSA-mw4p-6x4p-x5m5, GHSA-69fq-xp46-6x23).

## 2026-12-09 — Phase 2 PR 2 (make scan and the four security jobs)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: after PR 1 was merged and runbook step 1 done, build PR 2 only (branch
  `ci/p2-make-scan`): `make scan` with Gitleaks, Trivy fs, Trivy config and Hadolint as
  containers pinned by digest, and the CI jobs `secrets`, `dockerfile`, `deps` and `iac` calling
  the same targets, with reports in the job summary and as artifacts; then open the PR and stop.
- What I accepted: PR 2 as it implements the plan decisions D1, D2, D5–D9 and D15 (scanners as
  pinned containers called from the Makefile, the failure policy, redaction, reports in the job
  summary and as artifacts, the exception process, the Compose gap recorded instead of scanned);
  reviewed PR 2 (#12).
- What I rejected and why: nothing at review.
- What I verified myself: all seven checks (`lint`, `test`, `build`, `secrets`, `dockerfile`,
  `deps`, `iac`) were green on PR 2 (first run 1 min 35 s from start to finish); `make scan`
  passed on my machine; the two `git grep` checks printed nothing; `gitleaks` found no leaks; the
  `.env` filter in "Files changed" matched no files.
- Design points the agent added beyond the plan (for review): Trivy 0.77.0 chosen after reading
  the March 2026 advisory (0.69.4–0.69.6 were malicious; digest pins were not affected); Trivy
  runs with `--disable-telemetry` (it sends usage data to Aqua by default); every scanner runs as
  the calling user with the repository mounted read-only and only `reports/` writable; Gitleaks
  prints findings with `--verbose` but redacted; four Hadolint warnings handled with inline
  ignores and a reason (DL3022 ×3, named build context; DL3067, the deliberate `scratch` copy);
  the `iac` job skips the 80 MB vulnerability database (config checks do not need it), only
  `deps` caches it per day; the planned `trivy.yaml` was left out so every flag is visible in the
  Makefile; ADR 0015 (planned for PR 3) is written now because the gates start here, and PR 3
  will extend it for the image scan; while checking step 1 the agent found that the ruleset still
  allows merge, squash and rebase (only rebase was planned) — recorded in the runbook as an
  open item; a fresh-checkout bug (Docker creating `reports/` as root) was found by the negative
  tests and fixed before the PR.

## 2026-12-09 — Phase 2 PR 3 (image scan and SBOMs in the build job)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: after PR 2 was merged and runbook step 2 done (seven required checks, rebase
  only), build PR 3 only (branch `ci/p2-image-scan`): `make scan-images` and `make sbom` (each
  image saved with `docker save`, then Trivy image as the gate, Syft SPDX JSON, Grype report
  only), the PR `build` job scanning the images it built (gap G1), the ADR updates, and commit my
  `ruleset-step2.png`; nothing that needs AWS credentials; then open the PR and stop.
- What I accepted: PR 3 as it implements the plan for gap G1 and decision G5 (Trivy image as the
  gate on saved image tars, Syft SPDX JSON per image, Grype report only) with the design points
  below; reviewed PR 3 (#13).
- What I rejected and why: nothing at review.
- What I verified myself: all seven checks were green on PR 3 (first run 2 min 05 s from start to
  finish; `build`, now with the image scan and SBOMs, 2 min 00 s); `make build`, `make
  scan-images` and `make sbom` passed on my machine; the two `git grep` checks printed nothing;
  `gitleaks` found no leaks; the `.env` filter in "Files changed" matched no files.
- Design points the agent added beyond the plan (for review): Syft 1.57.2 and Grype 0.122.1
  (latest releases) pinned by digest; the image tars live in `~/.cache/paynudge/images`, outside
  the repository, so the source scans never walk 260 MB files; a tar is saved again only when the
  image ID changed (`.github/scripts/save-images.sh`), so `scan-images` and `sbom` share one
  `docker save`; all three images are scanned before the gate decides; the text report uses
  Trivy's `--table-mode detailed` (experimental) so the job summary is not filled by 100 rows of
  clean Python packages; Syft and Grype need `--tmpfs /tmp:mode=1777` to run as a non-root user,
  and their update checks are turned off; the `build` job only restores the Trivy cache
  (`actions/cache/restore`, same SHA) and does not save it; the SBOM and Grype steps run even when
  the Trivy gate fails; Grype's 3.6 GB database is not cached yet (measure first, P2-AC-06); the
  gate was shown to fail on an old Python base image (15 CRITICAL) before the PR; found while
  scanning: 0 CRITICAL but 51–54 HIGH in the Debian base, some (OpenSSL) already fixed by Debian,
  so the base image digests are due for an update.

## 2026-12-09 — Phase 2 PR 4 (release workflow to GHCR)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: after PR 3 was merged, build PR 4 only (branch `ci/p2-release`): `release.yml` on
  push to `main`, a matrix over the three images reusing `make build`, `make scan-images` and
  `make sbom` (no scanner command lines in the workflow), one SBOM artifact per image kept 90
  days, a push to GHCR only after the gate passed and of the exact image that was scanned, tags =
  full git SHA only, `packages: write` on the push job only, `GITHUB_TOKEN` login, concurrency
  without cancelling, every action pinned to a SHA that was looked up; validate locally what a pull
  request cannot run, say what stays untested, update the docs; then open the PR and stop.
- What I accepted: PR 4 as it implements the release workflow with the design points below
  (ADR 0016: a `scan` job per image with the same Make targets, a `push` job with
  `packages: write` that pushes the scanned tar, full-SHA tags only); reviewed PR 4 (#14).
- What I rejected and why: nothing at review.
- What I verified myself: all seven checks were green on PR 4 (first run 2 min 23 s from start to
  finish; `build` 2 min 19 s); `make build`, `make scan-images` and `make sbom` passed on my
  machine; the two `git grep` checks printed nothing (the only hit is the old PR 2 evidence comment
  that describes the fake key's shape, "AKIA plus 16 random characters", not a key); `gitleaks`
  found no leaks; the `.env` filter in "Files changed" matched no files. Still to check after the
  merge: the first release run on `main` and the GHCR packages (runbook step 3,
  `docs/evidence/p2/pr4-release-evidence.md`).
- Design points the agent added beyond the prompt (for review): ADR 0016 instead of only extending
  ADR 0015, because the release design (two jobs, tar hand-off, two digest checks) has its own
  options and trade-offs; two jobs per image (`scan` without and `push` with `packages: write`),
  and `push` needs all three scans, so a release publishes all three images or none; the hand-off
  artifact holds the tar and its image ID (`save-images.sh` already wrote it) and is kept 1 day;
  `push-image.sh` checks the tag before logging in (`--dry-run`), checks the loaded image ID, and
  after the push reads the manifest back from GHCR and compares the image configuration digest
  with the scanned tar (valid for both Docker image stores; locally the containerd store pushes the
  index unchanged, so the GHCR digest equals the scanned image ID); `docker login
  --password-stdin` and `docker logout` instead of `docker/login-action` (one third-party action
  fewer); `actions/download-artifact` v8.0.2, which fails on a digest mismatch; the Compose file
  now tags the images `${IMAGE_TAG:-local}` and `make build` builds only `IMAGE_NAMES`, so
  `make build IMAGE_NAMES=api IMAGE_TAG=<sha>` works locally (the Makefile comment already
  claimed `make build` used `IMAGE_TAG`, which was not true until now); the reports are a
  separate 14-day artifact that leaves out the SBOMs, so a run has exactly three SBOM artifacts;
  the SBOM step failing (for example Grype's database download) also blocks the push; the whole
  flow was simulated locally against a throw-away `registry:3` on 127.0.0.1 (pinned by digest,
  test only), which found that `docker manifest inspect` needs `--insecure` for a plain-HTTP
  registry (test-only switch `RELEASE_REGISTRY_INSECURE`); GitHub's documentation says a new
  package starts private and that making it public cannot be undone, which is now in the runbook
  step 3; the Gitleaks pre-commit hook flagged `paynudge-api:<40-hex SHA>` in the evidence as a
  `generic-api-key` (12 false positives), so instead of a `.gitleaksignore` entry (ADR 0015 allows
  none without an ADR) each evidence file names the SHA once in its header and writes `<SHA>`
  below. The real workflow logs are not affected (Gitleaks scans the repository, not the logs).

## 2026-12-10 — Phase 2 PR 5 (Dependabot, README badges, PR 4 results)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: after PR 4 was merged and release run #1 was green, build PR 5 only (branch
  `ci/p2-dependabot`): `.github/dependabot.yml` for uv, npm, Docker, Docker Compose and GitHub
  Actions (weekly, grouped, low pull-request limit, labels, Conventional Commit prefixes, only
  directories that exist), check that Dependabot pull requests fit the pipeline and say what to do
  with them and with a major bump, the pr and release badges, the Dependabot settings in the
  runbook, the first release run recorded in ADR 0016, the README, CLAUDE.md and
  `pr4-release-evidence.md` (honestly: the red path is still not demonstrated), and my four
  screenshots committed; no AWS; then open the PR and stop.
- What I accepted: PR 5 as built, including the Dependabot configuration (five entries, weekly,
  minor and patch grouped per ecosystem with majors on their own, 7-day cooldown, labels and
  Conventional Commit prefixes) and the held-back updates in ADR 0017; reviewed PR 5 (#15).
- What I rejected or changed and why: nothing at review.
- What I verified myself: all seven checks were green on the latest commit of PR 5 (#15); an
  earlier `pr` run (#9) was cancelled by the newer push (concurrency), not failed. `make
  check-pins` passed; `make scan-secrets` found no leaks in 192 commits; the two `git grep` checks
  printed nothing (the only hits are comments in AI-USAGE and the PR 2 evidence describing the fake
  key's shape, not keys); the `.env` filter in "Files changed" matched no files. Before the merge
  I created the five labels (`dependencies`, `python`, `javascript`, `docker`,
  `github-actions`) and turned on Dependabot alerts and Dependabot security updates
  (`pr5-dependabot-settings.png`, runbook step 4). Still to check after the merge: the
  Dependabot tab (each of the five entries runs, the `uv` entry in particular) and the release
  run.
- Design points the agent added beyond the prompt (for review): ADR 0017 for the Dependabot
  decisions; minor and patch grouped per ecosystem while a major comes alone (the prompt said one
  pull request per ecosystem; majors are kept apart so one breaking update cannot block the
  routine ones); a 7-day `cooldown` against hijacked releases (security updates are not
  delayed); `ignore` rules for updates known to break or that are decisions rather than updates:
  Python minor and major (stack is 3.12), Node.js and `@types/node` major (26 LTS), PostgreSQL
  major (data directory), the uv image and `uv_build` (an image bump alone would make
  `required-version = "==0.13.12"` refuse to run), TypeScript `>=6.1.0` and ESLint `>=10` (not
  supported by `eslint-config-next` 16.5.0); the three Dockerfiles in one `docker` entry
  (`directories`), so api and worker get the same python digest in one pull request; a local
  check script (`pr5-dependabot-checks.sh`) for structure, directories, coverage of every
  manifest, ignore names, and `make check-pins` on a Dependabot-style action line plus a tag-only
  line that must fail; found that Dependabot does not create custom labels (runbook step 4 creates
  them before the merge) and does not read the Makefile, so the six scanner images stay manual;
  found that `gh` lacks `read:packages`, so the tag list was read anonymously from the registry
  (`pr4-ghcr-tags.sh`, which also proves the packages are public) instead of `gh api`; kept the
  `pr4-` prefix of the screenshots and renamed the placeholders in the evidence file (every other
  file in the folder uses the `prN-` prefix); explained the grey **Latest** badge on the GHCR
  package pages (GitHub's newest-version label, not a tag); noted two risks only GitHub can show:
  the `uv` entry and `required-version`, and digest refreshes under an unchanged tag (treated as
  not covered); corrected ADR 0015, which said Dependabot would move base-image digests in
  general.

## 2026-12-10 — Phase 2 PR 6b (INC-001 vulnerable base image drill)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: after PRs 1–5 were merged and the Gitleaks drill (PR 6a) finished, run the
  INC-001 drill on one branch (`drill/p2-inc-001-vulnerable-base-image`): pick the smallest
  Dockerfile, pin an old but real base image by digest that the repository's own Trivy gate
  fails on (a CRITICAL with a fix), commit it alone, open one PR and stop for my red screenshots;
  then the fix to a current digest with the local checks, the incident report in the spec's
  format with a drill log and the evidence table, `versions.md` and the affected ADR and README
  lines; no `.trivyignore` entry, no AWS, never merge.
- What I accepted: the plan of one branch and one PR with the vulnerable worker base image first and the
  fix after; the worker Dockerfile as the target; the old image `python:3.12.11-slim-trixie` pinned by
  digest; the fix that reuses the digest `main` already uses; the incident report and drill log format.
- What I rejected or changed and why: I did not use the agent's "Yes, commit them" suggestion. I asked
  for five screenshots (not four) to be committed, with `pr6b-red-trivy-log-2.png` and
  `pr6b-green-pr-list.png` named in the drill log and the report. I kept the pr5 and pr6a
  screenshots out of this PR for PR 7, so each PR keeps one concern.
- What I verified myself: on GitHub, PR #17 showed `build` red with 1 failing and 6 passing checks
  and the merge button greyed out; the Trivy step showed `Total: 131 (HIGH: 125, CRITICAL: 6)` for
  the worker and `FAILED for worker` with exit code 2; `secrets` was green. After the fix all 7
  checks were green and the merge button was active. I checked that the five screenshots show no
  email, key or token. The local test and scan numbers were run by the agent, and I read them in
  its report and in the CI logs.
- Design points the agent added beyond the prompt (for review): the worker Dockerfile was chosen
  because it has no `test` or `check` stage, so `make test` and `make lint` do not depend on it;
  both of its `python` stages were changed so the virtual environment is built and run on the
  same Python; the drill image is `python:3.12.11-slim-trixie`, the same Python minor and Debian
  release as the current pin, so the only fault is a stale digest (the October 2023 bookworm image
  of PR 3 was kept as a fallback and not needed); before the push the whole `build` job was run
  locally on all three images to make sure only the worker would fail; Trivy's database download
  timed out twice on the local connection, so it was refreshed once with the same pinned image and
  `--timeout 20m` without changing the Makefile; the fix is the digest `main` already uses, after
  checking that `python:3.12-slim-trixie` still points to it; the incident timeline separates the
  gate's failure (1 min 18 s after the PR opened) from the red check (2 min 37 s, because the SBOM
  steps run after a failed gate), and the time to recovery separates the screenshot hold from the
  hands-on fix; the evidence files leave out `docker run` lines and home paths; `versions.md`
  records the drill image as never used on `main`.

## 2026-12-10 — Phase 2 PR 7 (evidence, acceptance document and cleanup)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: the last Phase 2 pull request, docs and evidence only (branch
  `docs/p2-evidence-acceptance`): commit my five remaining screenshots after checking them; copy
  the four Gitleaks drill files (never a `*.raw.txt`) and record the screenshot times and the
  first green `secrets` check in the drill log; measure the median pull-request pipeline time
  with `gh` and code (P2-AC-06); write the Phase 2 acceptance table with a known-gaps list; put
  the drill branch in the past tense in ADR 0015 and the runbook; no AWS, no workflow,
  Dockerfile or `.trivyignore` change; open one PR and never merge it.
- What I accepted: the plan to prove every acceptance criterion with files in the repo; the median PR time computed in Python from the raw gh output, with the excluded runs and their reasons; the extra release check for runs #1 to #3; the acceptance table with a known gaps list; removing the GitHub job id from the drill log; the past tense wording of the drill branch in ADR 0015 and the runbook.
- What I rejected or changed and why: I chose docs/evidence/p2/phase2-acceptance.md instead of the path in my prompt, so Phase 2 follows the Phase 1 convention. No Phase 2 plan file was written, because plans were agreed in chat and are logged in AI-USAGE. I allowed the app to track PR 18 (read only), but the tracking did not work because the app's own gh is not signed in, so the agent read CI with gh in WSL instead; I did not allow any merge.
- What I verified myself: PR 18 showed 7 of 7 checks green with no conflicts; the Files changed list has no .raw or .env file; the acceptance table maps each P2-AC to evidence files in the repo. The local test, scan and median numbers were run by the agent, and I read them in its report.
- Design points the agent added beyond the prompt (for review): no Phase 2 plan file was added,
  because Phase 1 has none either (both plans were agreed in the chat and summarised in this
  log); the acceptance table is `docs/evidence/p2/phase2-acceptance.md`, next to Phase 1's, not
  `docs/phase2-acceptance.md` (the owner chose this when asked); the median script
  (`pr7-pr-run-times.sh`) asks `gh` only for fields without names or emails, checks every run is
  attempt 1 and prints why each run is left out: #9 cancelled, #13 and #14 red on purpose
  (median 2 min 05 s over 15 runs, 2 min 17 s over the 11 runs with the image scan, so no cache
  is proposed); a second read-only script (`pr7-release-checks.sh`) checks all three release
  runs, not only run #1, for three SBOM artifacts and full-SHA-only GHCR tags, so P2-AC-03 and
  P2-AC-05 rest on every run; the GitHub job id in the drill log was removed so the 12-digit
  `git grep` check stays clean; the measured time was also recorded where ADRs 0014 and 0015
  said "measure first"; the known gaps also name the undemonstrated release red path, the
  release layer cache the spec asks for (deferred, not added) and the Compose gap; the README
  status now links the Phase 2 table.

## 2026-12-11 — Phase 3 PR 1 (Terraform foundation: state bucket bootstrap and empty prod environment)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: start Phase 3 with PR 1 only, code and docs only (branch
  `infra/p3-terraform-foundation`): `infra/terraform/bootstrap` creating the remote state bucket
  (versioning, SSE, Block Public Access, TLS-only policy, name from a variable plus the account ID
  read at runtime) and `infra/terraform/envs/dev` as an empty root module on the S3 backend with
  `use_lockfile = true` and no DynamoDB; region `ap-southeast-1` everywhere; Terraform `>= 1.17`,
  the AWS provider pinned with `~>` and the lock files committed; `default_tags`
  `project = paynudge`, `managed_by = terraform`; ADR 0018; a runbook with the manual steps for
  me; `terraform fmt -check` and `validate` in the Makefile; no `terraform apply`, no `aws`
  command, no account ID, email, key or profile name in the repository; open one PR, never merge.
  Follow-up on the same branch and PR #19: rename `envs/dev` to `envs/prod` with `git mv`, remove
  the old `envs/prod/.gitkeep`, update every mention, and change `default_tags` to the Phase 0 tag
  keys exactly as recorded (`project`, `env = prod`, `owner`, `managed-by`), no account ID or
  email in a tag value; re-run the checks, push, never merge.
- What I accepted: The Terraform foundation as written: a separate bootstrap module that creates the S3 state bucket (versioning, encryption, public access blocked, TLS only), the prod root on that bucket with the native lockfile instead of DynamoDB, region ap-southeast-1, and the provider pinned to ~> 6.75.0. I also accepted SSE-S3 instead of a KMS key to save about 1 USD a month, with the one Trivy finding ignored on that resource only and written down in ADR 0015.
- What I rejected or changed and why: I changed the environment folder from envs/dev to envs/prod, because the Phase 3 spec and CLAUDE.md say prod and my own prompt said dev by mistake. I also changed the tags from two to the four Phase 0 recorded (project, env, owner, managed-by) so they match my earlier docs. I did not let the AI run terraform apply or any aws command.
- What I verified myself: Before starting, I found that the AWS CLI was logged in as root, so I moved to a separate IAM user with MFA and AdministratorAccess, and checked with aws sts get-caller-identity that it shows the IAM user. I found an old access key in the credentials file, saw it was dead (InvalidClientTokenId), and deleted the file, so there is no long-lived key left in WSL. I also checked that a monthly budget alert exists. I reviewed the PR report and its seven passing CI checks.
- Design points the agent added beyond the prompt (for review): the provider is pinned to
  `~> 6.75.0` (patch updates only, closest to CLAUDE.md's "exact version" while using `~>`); the
  bucket also gets `BucketOwnerEnforced` (ACLs off) and `force_destroy = false`, so Terraform
  cannot delete it while it holds state; SSE-S3 instead of a customer managed KMS key (1 USD a
  month), so Trivy's AWS-0132 (HIGH) is ignored inline on that one resource with the reason, and
  ADR 0015 now says when an inline Terraform ignore is allowed; bucket access logging is left off
  and Trivy's AWS-0089 (LOW) stays visible in the report; the bucket name is passed to
  `terraform init` with `-backend-config` from the bootstrap output, so no file holds the account
  ID; the bootstrap state stays local and uncommitted (it contains the account ID), with a copy
  outside the repository and an import procedure if it is lost; `make tf-validate` uses
  `init -backend=false -lockfile=readonly`; `.gitignore` now also ignores `*.tfplan`, Terraform
  override files and `*.raw.txt`; the empty `bootstrap/.gitkeep` was removed (the empty
  `envs/prod/.gitkeep` went with the rename); the state key is `envs/prod/terraform.tfstate`; the
  tag set is the same in both root modules, so the bootstrap bucket is tagged `env = prod` too;
  the region and tags are written in the provider block, not variables; the `pr.yml`
  workflow is unchanged (the separate `terraform.yml` of spec task 4 comes in a later PR).

## 2026-12-12 — Phase 3 PR 2 (prod environment: network, EC2, IAM, ECR, backups, SES)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: re-read the Phase 3 spec, `CLAUDE.md` and ADR 0018, then show a plan for PR 2
  before any code: the resources it adds (from the spec), the monthly cost of each in
  `ap-southeast-1`, and what I run after merging. Rules: no NAT Gateway, `ap-southeast-1` only,
  the Phase 0 tags, no account IDs in the repository, no `terraform apply` and no `aws` command,
  one PR, never merged by the agent. After the plan I approved it with its three decisions (the
  inline Trivy ignores, `force_destroy` on the backup bucket and `force_delete` on ECR, and the
  `/paynudge/prod/*` secrets path) and asked for three additions: the runbook covers
  `ssh-keygen` (ed25519, private key only in WSL `~/.ssh`, only the `.pub` in
  `terraform.tfvars`), finding my public IP as a /32, and what to do when my home IP changes
  (edit, plan, apply; SSM as the fallback); ADR 0019 records the destroy trade-off and the cost
  while the instance is stopped (about 6 to 7 USD); `docs/versions.md` says the t3.small and gp3
  prices are unverified and must be checked in the AWS Pricing Calculator. Open the PR on
  `infra/p3-prod-environment` and report when CI is green.
- What I accepted: The PR 2 plan: one VPC with a single public subnet and no NAT Gateway, one t3.small instance with an Elastic IP, IMDSv2 and an encrypted disk, a security group where SSH is limited to my own /32, three ECR repositories, a backup bucket, SES identities in sandbox mode, and a narrow secrets path /paynudge/prod/*. I accepted force_destroy and force_delete so terraform destroy works, knowing that a destroy also deletes backups and images. I also accepted the AI's change from four to three Trivy ignores after it showed that the 80/443 ignore hid nothing.
- What I rejected or changed and why: I did not approve the plan as it was. I added three things first: an ssh-keygen and home-IP step in the runbook, the monthly cost while the instance is stopped (about 6 to 7 USD) in ADR 0019, and a note that the t3.small and gp3 prices are unverified. I ruled out a NAT Gateway because it would cost tens of dollars a month for a small app.
- What I verified myself: I created the ed25519 SSH key pair in WSL ~/.ssh, checked that the private key has owner-only permissions, and checked that git status shows nothing from it. I looked at my AWS credits (all valid until May 2027) and confirmed that Terraform runs under my IAM user, not root. I reviewed the PR report and its seven passing CI checks.
- Changes from the approved plan (for review): **three inline Trivy ignores, not four.** The plan
  listed AWS-0107 for the 80/443 rules, but in Trivy 0.77 AWS-0107 flags only SSH and RDP open to
  the world: a scan with every ignore line removed showed AWS-0132, AWS-0104 and AWS-0178 and no
  AWS-0107 on the web rules, and opening the SSH rule to `0.0.0.0/0` in a temporary copy made
  AWS-0107 fail (HIGH). An ignore that hides nothing was therefore left out (ADR 0019).
- Design points the agent added beyond the prompt (for review): `make tf-validate` now runs in a
  separate `TF_DATA_DIR` under `~/.cache/paynudge/tf-validate`, because after my `terraform init`
  with the S3 backend even `init -backend=false` asked for AWS credentials; the instance is
  pinned to Amazon Linux 2023 release `2023.12.20261204` with kernel 6.18 by AMI name, with
  `ignore_changes = [ami]` so a new AMI build never replaces the instance (and the database on
  its root volume) by itself; CPU credits `standard` (no T3 surplus charges); IMDSv2 hop limit 1;
  the instance type is a local, not a variable; the subnet assigns no public IP (only the
  Elastic IP); the VPC's default security group is emptied; each security group rule is its own
  resource with a description; the role may also call `GetParametersByPath` on `/paynudge/prod`
  and may only `PutObject` into the backup bucket (no read, list or delete); the backup bucket's
  noncurrent versions expire after 7 days, unfinished uploads after 1 day, and stale delete
  markers are removed; the tags moved into `local.common_tags` so the root volume gets them
  explicitly, and resources get a `Name` tag; the three owner values (`ssh_allowed_cidr`,
  `ssh_public_key`, `ses_email_identities`) have validations and no default, with a
  `terraform.tfvars.example`; TFLint 0.66.0, already in WSL, was run by hand and recorded in
  `docs/versions.md`; ADR 0019 notes that the plan shows my IP and email addresses, which must be
  kept out of the public plan comment when `terraform.yml` comes (P3-AC-07).

## 2026-12-16 — Phase 3 fix PR #22 (SSH rule description, unwanted instance replacement)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Scope (merged, last commit `548f789`; this entry was added later, in PR #23): fix the two problems
  from the first apply of `envs/prod`: AWS rejected the apostrophe in the SSH rule's description,
  and the next plan wanted to replace the instance because `associate_public_ip_address = false`
  no longer matched once the Elastic IP was associated. The runbook got a note on each.
- What I accepted: removing the apostrophe from the SSH rule description, and removing `associate_public_ip_address` from `compute.tf` instead of using `ignore_changes`.
- What I rejected or changed and why: I did not apply the plan that wanted to replace the instance; I stopped and asked for a code fix first.
- What I verified myself: I applied the fix, saw "1 to add" then "No changes", logged in over SSH, confirmed the OS, 30 GB disk and that the metadata service refuses requests without a token (401).

## 2026-12-17 — Phase 3 evidence PR (first apply, acceptance table so far)

- Tool: Claude Code (desktop app), working through WSL Ubuntu
- Prompt intent: after my apply of `envs/prod` and the merge of PRs #19, #20 and #22, one docs and
  evidence PR (branch `docs/p3-evidence`): check my five redacted screenshots for an account ID, an
  IP address, an email address or a verification link, and stop if one shows any; write
  `docs/evidence/p3/phase3-acceptance.md` in the style of Phase 2, with Pass only where there is
  evidence and Pending for the work not done yet (P3-AC-01, P3-AC-02, P3-AC-06, P3-AC-07); a short
  redacted summary of the first apply, only from the facts I gave; this entry. No `terraform`, no
  `aws` command, `terraform.tfvars` not read, one PR, never merged by the agent.
- What I accepted: the structure of the acceptance table (Pass/Pending per P3-AC item), the apply excerpt, and the README and CLAUDE.md "Current state" updates.
- What I rejected or changed and why: I took the five screenshots myself, then my assistant found two more details (the first digits of the account ID in two bucket names, and the computer name in the terminal prompts); I approved covering them. I did not mark any pending item as Pass.
- What I verified myself: I ran the apply, the two parallel plans for the state lock, and the Tag Editor search in the AWS console as my IAM user. I confirmed the final plan shows "No changes", and looked at every screenshot to check that no account ID, IP, email or link is visible.
- Design points the agent added beyond the prompt (for review): before committing, the agent
  stopped on two details and asked: the cut-off bucket names in the Tag Editor screenshot showed
  the first two digits of the account ID, and the shell prompts in the lock screenshot showed the
  user and computer name that I had covered in the `Who` line; on my answer it covered both with
  black boxes and checked that no other pixel changed; P3-AC-04, not named in the prompt, is marked
  Pass from the PR 2 check log and the green `iac` job of PR #22; the table says that the state
  bucket's encryption and versioning are shown by code and not by a screenshot, and that the Tag
  Editor picture shows only the end of the list; the README status and the "Current state" lines
  of `CLAUDE.md` were updated, because both still described the environment before the apply.

## 2026-12-17 — Phase 4 plan and its PR 1 (GitHub OIDC role, SES from the containers)

- Tool: Claude Code (desktop app), reading and writing files; the owner runs git, docker, terraform
  and aws
- Prompt intent: a read-only Phase 4 plan first (smallest Ansible path, GHCR or ECR, how secrets reach
  the containers, what works with the instance stopped, which criteria each PR closes, risks); then,
  after my approval, PR 1 only, and the exact commands for me to run after the merge. No `terraform`,
  no `aws`, no merge by the agent.
- What I accepted: the six-PR plan; ECR through OIDC instead of staying on GHCR; destroying and
  re-applying `envs/prod` after this PR, while it is still empty; Amazon's `docker` package instead of
  Docker's official repository, which does not support Amazon Linux 2023; deferring P3-AC-07 until
  after Phase 5; no `logrotate`.
- What I rejected or changed and why: Nothing in the code was rejected. I decided to destroy and re-apply envs/prod now, while the server and ECR are empty, so it is cheap and also gives me the destroy/re-apply proof. I accepted Amazon's docker package instead of Docker's repo because Docker's repo does not support Amazon Linux 2023. I deferred the plan-comment workflow (P3-AC-07) and dropped logrotate to save time.
- What I verified myself: I looked up the repo ID and owner ID myself with the gh api command and gave them to Claude. I ran make tf-check and make scan-config (Trivy: 0 HIGH, 0 CRITICAL). I did not apply anything from this PR before merge. After merge I check each plan total (3 to add for bootstrap, 36 to destroy, 36 to add) before every apply.
- Design points the agent added beyond the prompt (for review): while planning, the agent found that
  email could not work in production: the instance role had no `ses:SendEmail` (ADR 0008 expected it)
  and hop limit 1 kept the containers from the role's credentials; the trust policy uses GitHub's
  subject format with owner and repository IDs, read from GitHub's API, because the older format in
  most guides would be refused for this repository; the role trusts the `main` branch only and can only
  push to ECR; `ssm:SendCommand` and the `prod` environment subject wait for the Phase 5 deploy job
  (ADR 0020).

## 2026-12-17 — Phase 3 PR 2 (release to ECR through the OIDC role)

- Tool: Claude Code (desktop app), reading and writing files; the owner runs git, docker, terraform
  and aws
- Prompt intent: after PR 1 was merged and applied (bootstrap 3 added; `envs/prod` destroyed and
  re-applied, 36 each; checks matched), build PR 2 only: the release workflow pushes to ECR through the
  OIDC role instead of GHCR; say which GitHub repository settings to make before the merge; keep
  account IDs out of the repository and the public logs.
- What I accepted: I accepted Claude's plan to push the images to ECR through the GitHub OIDC role, and to use one repository secret (AWS_ROLE_ARN) instead of repository variables, because my Actions logs are public and a secret is masked in them.
- What I rejected or changed and why: I rejected nothing. The only change from the spec (a secret instead of variables, spec 9.3) was Claude's proposal, I accepted it after the explanation, and it is recorded in ADR 0021.
- What I verified myself: I ran make lint and make scan myself: actionlint, check-pins, ruff and eslint passed, Gitleaks found no leaks in 300 commits, and Trivy found 0 HIGH and 0 CRITICAL. After merge I will check that the push log shows *** instead of the registry address and that each ECR repository holds only the commit SHA tag.
- Design points the agent added beyond the prompt (for review): no new action: the AWS CLI on the
  runner exchanges the OIDC token itself (`AWS_ROLE_ARN` and `AWS_WEB_IDENTITY_TOKEN_FILE`), all inside
  one step, so the keys never reach a variable, a file or the log; the role ARN is a repository
  **secret**, not the variable spec 9.3 lists, because GitHub prints variables unmasked in public logs;
  no `AWS_REGION` or `ECR_REGISTRY` variables (the region is fixed in code and the registry follows
  from the ARN); the script masks the account ID and the OIDC token, and the scripts' own log lines and
  the job summary name `paynudge/<name>:<sha>` without the registry host; a re-run of the push job does
  not fail on ECR's immutable tags when the same image is already there, but fails if another image
  holds the tag; tested locally with fake `curl`, `aws` and `docker` in seven cases (first push,
  re-run, wrong image under the tag, missing secret, wrong role, no `id-token` permission, bad tags),
  plus shellcheck and `check-pins`; open question recorded in ADR 0021: whether ECR's "keep 20 images"
  rule counts the build attestation of each release.

## 2026-12-17 — Phase 4 PR 3 (production Compose stack and Caddyfile)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git, docker and the local
  checks, never `terraform` or `aws`
- Prompt intent: build PR 3 only: `deploy/prod/docker-compose.yml`, `Caddyfile` and `.env.example`;
  only Caddy publishes ports, PostgreSQL and Redis on an internal network, fixed addresses for Caddy
  and web (ADR 0013), `/healthz` to the API, ECR images by full SHA with the account ID and region
  from variables, placeholders only; test locally with Caddy's local certificate and Mailpit while
  the instance stays stopped; close the ADR 0021 open question with the result of release run #10.
  One PR, not merged by the agent.
- What I accepted: the production Compose stack with Caddy as the only container with published ports, and four networks so only api, worker and Caddy can reach the internet (and use the instance role).
- What I rejected or changed and why: I asked Claude to make sure `make down` would keep the dev data before stopping the dev stack. Nothing else rejected.
- What I verified myself: I ran `make prod-local-up` and `make prod-local-check`, all PASS, opened the site and Mailpit in my browser, created an account, client and invoice and sent it, saw the email in Mailpit, and checked CI on the PR.
- Design points the agent added beyond the prompt (for review): four networks instead of two
  (`edge`, internal `frontend`, internal `backend`, `egress`), so web, the scheduler, migrations,
  PostgreSQL and Redis have no route to the internet or to the instance role, which hop limit 2
  opened to containers (ADR 0020); `egress` kept apart from `edge` so Docker's DNS never gives Caddy
  an API address the API does not trust; Caddy refuses `/metrics` paths itself on top of ADR 0004;
  HTTP/3 off because the security group opens only TCP 443; no Caddy access log, because paths hold
  public invoice tokens; Caddy runs as root inside its container with every capability dropped
  (non-root left to PR 5); a local-test override and `make prod-local-up/check/down` that run the
  e2e smoke check through Caddy over HTTPS against Caddy's root certificate; `make config` (CI job
  `test`) now validates the production file; Dependabot also watches `/deploy/prod`. Before stopping
  the development stack for the test (same subnet), the agent asked; `make down` keeps the volumes.

## 2026-12-17 — Phase 4 PR 4 (Ansible base setup, deploy.sh, first deployment)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git, docker, ansible against a
  local container and the local checks, never `aws`, `terraform` or `ssh` against the server
- Prompt intent: after a short plan and my OK, build PR 4 only: Ansible with a gitignored inventory,
  Amazon's `docker` package, the Compose plugin pinned by version and SHA-256, swap, a `paynudge`
  user, a systemd unit and `deploy.sh` (SSM through the instance role, `.env` mode 0600 through a
  temporary file, ECR login, pull by full SHA, start; no `set -x`, no plain `docker compose config`);
  Let's Encrypt staging first, production as a separate small change; a runbook of every command I
  run myself; an ADR. One PR, not merged by the agent.
- What I did myself on the server (owner-run):
  - Created the three secrets in SSM Parameter Store (database password, JWT secret, sender email) with my own commands.
  - Ran the Ansible playbook twice. The second run reported changed=0.
  - Ran the first deploy on the EC2 instance and confirmed the stack was healthy through Caddy.
  - Switched Caddy from the Let's Encrypt staging certificate to the production one and confirmed the browser showed a valid padlock.
  - Created a client and an invoice on the live site. The invoice email arrived through SES, and the scheduler sent the overdue reminder.
  - Rebooted the instance. systemd brought all 7 containers back to healthy on its own and the data was still there.
  - Checked that .env has mode 600 owned by paynudge and that only Caddy publishes ports 80 and 443.
- What needed fixing in the AI's work:
  - Amazon Linux's Docker 25 does not support gw_priority, so it was removed from the Compose file.
- What I learned:
  - Ansible is idempotent: running the playbook a second time changed nothing (changed=0).
  - systemd starts the whole stack again by itself after a reboot, so no manual step is needed.
  - Secrets are kept in SSM Parameter Store, not in the repository, and the server reads them at deploy time.
  - A staging Let's Encrypt certificate is useful for the first test, and then I switched to the real production certificate.
  - Only Caddy publishes ports (80 and 443). The other containers are not reachable from outside.
  - The server's Docker 25 lacks some features (gw_priority), so the Compose file had to be adjusted.
  - SES sandbox only sends to verified addresses, and the emails can land in spam.
  - The Postgres data volume survived the reboot.
- Design points the agent added beyond the prompt (for review): while planning, the agent found
  that Amazon Linux ships Docker 25, while the PR 3 Compose file used `gw_priority` (Docker 28.1);
  it removed the setting, which an internal network makes unnecessary; `deploy.sh` takes the region,
  the Elastic IP and the account ID from the instance itself (metadata and STS), so no owner value is
  in the repository or the inventory, and it pulls the release before it replaces `.env`, so a
  missing image leaves the running stack untouched; the unit runs `docker compose` as `paynudge` and
  is also used by `deploy.sh` (`reload-or-restart`), so a deployment and a boot start the stack the
  same way; Docker log rotation in `daemon.json`; `make ansible-test` runs the playbook twice against
  an Amazon Linux container of the AMI's release and requires `changed=0`, which also showed the
  exact Docker version the server will get; ansible-lint (already installed) reports 0 findings at
  the `production` profile; the SSM commands have no `--overwrite`, so the database password cannot
  be replaced by mistake; `versions.md` now records the Ansible actually used (pipx, core 2.21.7),
  not only the apt 2.16.3.

## 2026-12-21 — Phase 4 PR 5 (server hardening and database backups)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git, docker, ansible against a
  local Amazon Linux container, the local production stack and the local checks, never `aws`,
  `terraform` or `ssh` against the server, and did not merge
- Prompt intent: after a short plan and my OK, build PR 5 only (branch `infra/p4-hardening-backup`):
  SSH keys only through a drop-in checked with `sshd -t` and reloaded, not restarted; automatic
  security updates with dnf-automatic and no automatic reboot; Caddy as non-root with only what it
  needs; `backup.sh` (compressed `pg_dump`, upload with the upload-only instance role, no secrets in
  logs) with a systemd service and a nightly timer with `Persistent=true`; a restore runbook for the
  drill; ADR 0024 explaining why Redis is not backed up; a runbook of the commands I run on the
  server after the merge. One PR.
- What I decided:
  - I approved the plan with the nightly backup, no Redis backup and an upload-only instance role for the server.
  - I chose releasever = latest, because it gave 5 security updates instead of 0 with lock. This also means dnf-automatic can upgrade Docker when a Docker security update is released. Docker was 25.0.18 when I checked, and I saw the containers come back by themselves after the containerd and runc updates.
  - I did not merge the Dependabot PRs yet, so the version I demo is the version I tested.
  - I want the server to fix security problems by itself, and I want a backup I have actually restored.
- What I did myself on the server (owner-run):
  - Ran the Ansible playbook twice from the PR branch. First run: ok=37, changed=11, failed=0. Second run: ok=32, changed=0, failed=0, and no handler ran (idempotent).
  - From a new connection, checked that SSH password login and root login are refused (Permission denied (publickey)) and that key login works. Checked the real sshd settings with sshd -T.
  - Checked that Caddy runs as uid 10002 with CapEff all zero, that the existing Let's Encrypt certificate was kept (production issuer, no new request), and that /healthz returns ok.
  - Ran dnf-automatic by hand (1 package installed, 17 upgraded), confirmed no security updates remain available, rebooted, and confirmed all 7 containers healthy and /healthz ok with the new kernel.
  - Ran the first backup by hand and saw it in S3 with my own IAM user. Confirmed that the instance role gets AccessDenied for list, get and delete (three times).
  - Did the restore drill into a throwaway postgres container with no network: SHA-256 and S3 checksum matched, restore took 0.43 s, the whole drill took 346 s, and the row counts matched the backup log. Deleted the dump afterwards.
  - Stopped the instance.
- What needed fixing in the AI's work:
  - The runbook checked the kernel with `rpm -q kernel`, but the package on Amazon Linux 2023 is kernel6.18.
  - The restore runbook had no check for an empty $OBJ. When one AWS call dropped, `grep -F ''` matched every log line and the expected-counts file got wrong content.
  - An AWS CLI error printed the backup bucket name, which contains the account ID, on screen. The runbook did not send stderr away.
  - The runbook did not say that the first dnf-automatic run can update dbus and cut the systemctl connection (D-Bus connection terminated). The update itself finished fine.
- What I learned:
  - A backup only counts after I have restored it. The restore itself took under a second, the whole drill took about six minutes.
  - The server's role can only upload, so if the server is hacked the old backups can still not be read or deleted. I saw AccessDenied three times.
  - Caddy can serve ports 80 and 443 with no Linux capabilities at all (CapEff all zero), as a non-root user.
  - With sshd, the playbook validates the config first and then reloads, and I kept a second session open while it ran, so a mistake could not lock me out.
  - A second Ansible run with changed=0 shows the setup is repeatable.
  - Reboots are not automatic, so after kernel or glibc updates I have to reboot myself.
- Design points the agent added beyond the prompt (for review): while reading the AMI's container
  it found that Amazon Linux 2023 locks dnf to the AMI's release, whose repository gets no later
  fixes (0 security updates locked, 5 with `latest`), and asked before switching to `latest`; the
  drop-in is named `00-` because sshd keeps the first value it reads, and every run checks the
  values with `sshd -T` (a test showed that an earlier file does win); `dnf-plugins-core` for
  `dnf needs-restarting -r`; Caddy needs no capability at all (its binary's file capability has no
  effective bit), and a one-shot `caddy-volumes` with `CHOWN` and `DAC_READ_SEARCH` hands the server's
  root-owned certificate volume to UID 10002 (tested: `CHOWN` alone fails on the second run); the
  dump runs over PostgreSQL's local socket, so no password is used; the upload is one `PutObject`
  with a SHA-256 checksum and `--if-none-match '*'`, so an existing backup is never replaced; row
  counts in the log for the drill; `make backup-test` runs a copy of `backup.sh` against the local
  production stack with stand-ins for AWS, including a failed upload and a restore with equal row
  counts; `systemd-analyze verify` on the units in `make ansible-test`; three `AccessDenied` checks
  in the server runbook (list, read, delete) to show the instance role can only upload; the spec
  puts the restore drill in Phase 6 (P6-AC-02), not Phase 5.

## 2026-12-22 — Phase 4 PR 6 (Phase 4 evidence, acceptance table, Phase 3 update)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git and the local checks, never
  `terraform`, `aws` or `ssh`, and did not merge
- Prompt intent: a read-only plan first (which criteria have proof, what I still have to capture and
  what to cover); then one docs and evidence PR (branch `docs/p4-evidence`): the server outputs I
  pasted, written to files without changing a number; my screenshots, each checked for private values
  before it is copied; four of my raw logs read only to write redacted copies; the Phase 4 acceptance
  table; the Phase 3 table brought up to date; README, `CLAUDE.md` and the runbook links.
- What I accepted: I accepted the AI's plan to keep the raw logs out of the repository and commit only redacted copies, with one acceptance table that links each criterion to its evidence file.
- What I rejected or changed and why: My first certificate screenshot still showed the SHA-256 fingerprints, which can be searched in public Certificate Transparency logs and lead to the hostname. The AI caught this and I had it covered. The AI also overstated what the Tag Editor screenshot shows (it does not show the ECR repositories) and the wording was corrected.
- What I verified myself: I ran the server checks myself on 22 December (.env permissions, git history search for the three secrets with 0 matches, published ports, certificate dates), made the black-box copies of the screenshots, deleted the unredacted originals, and checked that all CI checks were green.
- What I learned: Redaction is not only about the visible text: certificate fingerprints and image metadata can also leak information. Tag keys are case-sensitive; our tag key is lowercase "project".
- Design points the agent added beyond the prompt (for review): while planning, it found that
  P4-AC-04, 05 and 06 had no server output in the repository although `CLAUDE.md` said so, and that
  the padlock screenshot proves nothing by itself; it stopped on the certificate screenshot, because
  the visible SHA-256 fingerprints can be looked up in the public Certificate Transparency logs and
  lead to the hostname (which contains the IP), and covered them after my answer; P3-AC-02 stays
  Pending, because the new Tag Editor screenshot shows the running environment and not the state
  after a destroy; the backup and restore evidence is in `docs/evidence/p6/`, where `restore.md`
  already pointed; the timer check was added to the server runbook.

## 2026-12-22 — Phase 5 PR 1 (rollback on the server)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git and the local checks, never
  `terraform`, `aws` or `ssh`, and did not merge
- Prompt intent: a read-only plan for Phase 5 first (design, PR split, risks, questions); then PR 1:
  a rollback in `deploy.sh`, tested locally, with a runbook and an ADR.
- What I accepted: the rollback design (the server records the current and the previous release).
- What I rejected or changed and why: Nothing.
- What I verified myself: I ran the server test myself.
- What I learned: The server must record the current and the previous release, otherwise there is nothing to roll back to.
- Design points the agent added beyond the prompt (for review): `.env` names the new release before
  it is known to be healthy, so the good releases are recorded separately and only after `/healthz`
  answers; `previous` works out by itself whether the last deployment failed; a second `previous` is
  refused, so it cannot bring the bad release back; a lock against two deployments at once; a rollback
  cannot cross a database migration, so none is merged before the submission.

## 2026-12-22 — Phase 5 PR 2 (deploy role and SSM document)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git and the local checks that do
  not need Terraform, never `aws` or `ssh`, and did not merge; the only Terraform command was the
  pre-commit hook's `terraform fmt`
- Prompt intent: PR 2 of the approved plan: the IAM role for the deploy job and the SSM document it may
  run, with the exact commands for me to plan and apply.
- What I accepted: the deploy role and the SSM document.
- What I rejected or changed and why: Nothing.
- What I verified myself: I ran terraform plan and apply myself, and I ran the document test.
- What I learned: The deploy role may do only one thing, run one SSM document on one tagged server. A small, exact permission is safer than a big one.
- Design points the agent added beyond the prompt (for review): a separate role instead of the spec's
  one role for push and deploy; our own SSM document instead of `AWS-RunShellScript`, which would accept
  any command as root; the trust policy also checks the branch, because the subject of a job in an
  environment does not name it; a document test that redeploys the live release, so nothing changes.

## 2026-12-22 — Phase 5 PR 3 (deploy workflow and smoke test)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git and the local checks, never
  `terraform`, `aws` or `ssh`, changed no GitHub setting, and did not merge
- Prompt intent: PR 3 of the approved plan: deploy the scanned commit from `main` through the `prod`
  environment, a manual run with a SHA or `previous`, a smoke test with a dedicated user, no secret in the
  logs, and one checklist of what I must set up before the merge.
- What I accepted: the deploy workflow and the smoke test.
- What I rejected or changed and why: I did not let the AI run terraform, aws or GitHub settings commands. I ran them myself.
- What I verified myself: I created the prod environment (main branch only) and its 4 secrets myself, registered the smoke user, merged on GitHub, watched the first automatic deploy (4 min 12 s), and ran a manual rollback (57 s) and a roll forward.
- What I learned: GitHub Actions can reach AWS through OIDC without long-lived keys, and a smoke test checks the real site after every deploy.
- Design points the agent added beyond the prompt (for review): the job passes only if `deploy.sh` itself
  says that the requested release is live; the smoke test also runs after a failed deployment; the
  server's output is filtered and prefixed, because the logs are public; the smoke test can be run against
  the live site before the merge; both scripts have local tests with stand-ins.

## 2026-12-24 — Phase 5 PR 4 (INC-002: a release that cannot start)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git, the local checks and a local
  rehearsal, never `terraform`, `aws` or `ssh`, and did not merge
- Prompt intent: a deliberately broken release that passes every CI check but whose API refuses to start
  in production, and one checklist for the drill (backup, UTC times, rollback, screenshots, what not to
  merge).
- What I accepted: the INC-002 drill script and runbook.
- What I rejected or changed and why: I fixed the key path placeholder (CHANGE_ME) before running the script.
- What I verified myself: I took the backup first, then typed merge and rollback myself. I measured the outage (143 s), detection (8 s) and rollback (29 s), and saw the site go down (502) and come back.
- What I learned: Green CI does not mean production works. The API could not start in production because SUPPORT_EMAIL was missing, and only the rollback (29 s) brought the site back.
- Design points the agent added beyond the prompt (for review): the check is in the API's start-up and not
  in the shared settings, so the migrations still run and only the API fails; the bad change is one commit
  of its own, so PR 5 can revert it and keep the runbook; the failure and the rollback were rehearsed
  locally with the production Compose file; the drill block writes down the times itself and was tested with
  stand-ins, which showed that the installed `gh` returns no step times (now read from the API).

## 2026-12-24 — Phase 5 PR 5 (INC-002 revert and a visible change)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git and the local checks, never
  `terraform`, `aws` or `ssh`, and did not merge
- Prompt intent: revert the bad release of the INC-002 drill, add a footer text so that the new release
  can be seen on the live site, and one short checklist for the merge.
- What I accepted: the revert and the footer.
- What I rejected or changed and why: Nothing.
- What I verified myself: Before merging I checked that all 7 checks were green and exactly 7 files changed. I merged on GitHub, saw the footer on the live site and logged in (data intact). Merge to live took 4 min 26 s.
- What I learned: A bad release is fixed by a revert, so the history stays. After a green run I must still open the live site myself.
- Design points the agent added beyond the prompt (for review): only the bad commit is reverted, the drill
  runbook stays; it checked that `apps/` was then identical to the release that was live before the drill;
  the footer is in the root layout, so it shows on the login page too, without signing in.

## 2026-12-24 — Phase 5 PR 6 (INC-002 report, acceptance table, evidence)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git, the local checks and read-only
  GitHub queries, never `terraform`, `aws` or `ssh`, and did not merge
- Prompt intent: the INC-002 incident report from my measured times, the Phase 5 acceptance table with an
  evidence file for each criterion, my twelve screenshots, each checked for private values first, the README
  numbers, and a note on the backup timer.
- What I accepted: the incident report, the acceptance table, the README updates, and the screenshot copies with black boxes and cropping made by the chat assistant (I checked them).
- What I rejected or changed and why: The clients page screenshot was left out because it showed an e-mail address. Originals are kept in a private folder.
- What I verified myself: I took the run times from GitHub (my own gh output and the Actions pages) and looked at every screenshot before it went in.
- What I learned: Evidence in a public repo must not show host names, IPs, e-mails or fingerprints, and every number must come from the real run on GitHub.
- Design points the agent added beyond the prompt (for review): the run times were read again from GitHub and
  match mine; the image metadata was checked too, not only the visible picture; the report says that most of
  the outage was the wait for a person; the follow-ups are listed as open, not promised.

## 2026-12-24 — Phase 7 PR 1 (README, submission page, demo script)

- Tool: Claude Code (desktop app), working through WSL Ubuntu; it ran git, the local checks and read-only
  GitHub queries, never `terraform`, `aws` or `ssh`, and did not merge
- Prompt intent: the README as a front page for the instructor (diagram, tools, pipeline, measured numbers,
  honest limitations), a one-page submission guide with a 3-minute path, and a 6-minute recording script that
  says what to hide. Added later: an ADR for one EC2 instance instead of EKS, the diagram sources, and one honest
  sentence about what the spec asks for and the repository does not have.
- What I accepted: I accepted the AI-written README, SUBMISSION.md, the demo script, ADR 0028, the docs/architecture/ diagrams, and the honest "Still open" list in the README.
- What I rejected or changed and why: I decided not to add a title card or an end card to the video, and I published it on LinkedIn instead of YouTube.
- What I verified myself: I ran the infrastructure commands (Terraform, AWS CLI, Docker and SSH) myself and merged every pull request myself. The AI ran git and the local checks. I recorded the demo video and checked each spoken line against the page it is shown on. I opened the LinkedIn post in a private window to check that it is public.
- What I learned: I learned that CI never starts the production stack, so green CI does not prove production is configured the same way. I learned this from INC-002.
- Design points the agent added beyond the prompt (for review): the old README detail moved to
  `docs/REFERENCE.md` instead of being deleted; it pointed out that the course allows 5 minutes, and I chose the 4:55 version;
  the sending is recorded on the local copy, because the live site's confirmation box shows the host name.
