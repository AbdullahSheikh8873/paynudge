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
- What I rejected and why: _to be filled in by the owner._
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
- What I accepted: _to be filled in by the owner after review._
- What I rejected and why: _to be filled in by the owner after review._
- What I verified myself: _to be filled in by the owner after running the "check it yourself"
  commands in the PR 3 description._
