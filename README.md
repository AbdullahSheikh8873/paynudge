# PayNudge

[![pr](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/pr.yml/badge.svg?event=pull_request)](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/pr.yml)
[![release](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/release.yml/badge.svg?branch=main&event=push)](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/release.yml?query=branch%3Amain)

A small invoicing web application that reminds clients automatically until an invoice is paid,
built to demonstrate production DevOps practice on AWS.

> **Status:** Phase 1 (application and containers) is complete
> ([acceptance table](docs/evidence/p1/phase1-acceptance.md)). Phase 2 (CI and DevSecOps) is
> complete ([acceptance table](docs/evidence/p2/phase2-acceptance.md)); the median pull-request
> pipeline takes 2 min 05 s. Phase 3 (AWS infrastructure with Terraform) is in progress
> ([acceptance table so far](docs/evidence/p3/phase3-acceptance.md)): the state bucket and the
> `prod` environment (network, EC2 instance, ECR, backup bucket, SES identities) are applied, and the
> GitHub OIDC role is applied; releases go to Amazon ECR through it. `terraform.yml` is deferred until
> after Phase 5. Phase 4 (server configuration and first deployment) is complete
> ([acceptance table](docs/evidence/p4/phase4-acceptance.md)): Ansible configures the server, the
> stack runs over HTTPS with a Let's Encrypt certificate and starts again by itself after a reboot,
> and real reminder emails go out through SES. Phase 5 (automatic deployment, rollback, incident
> drill) is complete ([acceptance table](docs/evidence/p5/phase5-acceptance.md)): a merge is live in about
> 4.5 minutes, and a rollback takes under a minute. The server is hardened, and a nightly timer backs up its
> database to S3
> ([ADR 0024](docs/adr/0024-server-hardening-and-database-backups.md)); a restore drill took 346 s
> ([evidence](docs/evidence/p6/p6-restore-drill-redacted.txt)).

## Quick start (local)

Requirements: WSL Ubuntu with Docker and GNU Make (see [ADR 0001](docs/adr/0001-local-toolchain-in-wsl.md)).
No Python or Node.js is needed on the host to run the stack or the tests.

```bash
git clone <this repository's URL> && cd PayNudge
make up      # create deploy/local/.env with random passwords, build, start, wait until healthy
make seed    # demo user demo@example.com (password: DEMO_PASSWORD in deploy/local/.env)
make ps      # every service; `migrations` shows "Exited (0)", the rest "healthy"
make e2e     # end-to-end smoke check of the whole Phase 1 flow; prints PASS/FAIL per step
make test    # pytest with coverage (real PostgreSQL and Redis), then the web unit tests
make lint    # workflow checks (pinned actions, actionlint); ruff on the API; ESLint and tsc on the web app
make build   # build the three runtime images, as the CI `build` job does (no push; IMAGE_TAG=local)
make scan    # Gitleaks, Trivy fs, Trivy config and Hadolint, as the CI security jobs do
make scan-images  # after make build: Trivy on the three images, as the CI `build` job does
make sbom    # after make build: Syft SBOM (SPDX JSON) per image, then Grype on each (report only)
make tf-check  # terraform fmt -check and validate on infra/terraform (no AWS access)
make prod-local-up    # after make down and make build: the production stack locally (deploy/prod/README.md)
make prod-local-check # its routing, headers, TLS, ports, networks and the e2e flow through Caddy
make ansible-check    # playbook syntax check, shellcheck on deploy.sh and backup.sh
make ansible-test     # the playbook twice against a local Amazon Linux 2023 container (second run: changed=0)
make deploy-test      # deploy.sh through deployments, failures and rollbacks, with stand-ins (seconds)
make deploy-workflow-test  # the deploy workflow's two scripts, with stand-ins for aws and curl (seconds)
make backup-test      # with prod-local-up running: backup.sh with AWS stand-ins, then a restore of its dump
make logs    # follow JSON logs from every service
make down    # stop everything (the database volume is kept)
```

| URL | What |
|---|---|
| <http://localhost:3000> | **The web app**: register, log in, manage clients |
| <http://localhost:8000/healthz> | Liveness: the API process is up |
| <http://localhost:8000/readyz> | Readiness: PostgreSQL and Redis are reachable (503 if not) |
| <http://localhost:8000/docs> | Interactive API documentation (register, log in, then **Authorize** with the access token) |
| <http://localhost:8025> | Mailpit: every email the local stack sends lands here; nothing leaves your machine |

Authentication: `POST /v1/auth/register`, `/login` and `/refresh`. Passwords are hashed with
Argon2id; access tokens last 15 minutes and refresh tokens 7 days. Refresh tokens cannot be
revoked early — see [ADR 0006](docs/adr/0006-stateless-refresh-tokens.md). Failed logins and
registrations are rate-limited per browser address: the web server passes the browser's address
in `X-Forwarded-For`, and the API believes that header only from the web container
(`TRUSTED_PROXY_IPS`, [ADR 0013](docs/adr/0013-rate-limits-see-the-browsers-address.md)).

`make e2e` runs [apps/api/tests/e2e/smoke.py](apps/api/tests/e2e/smoke.py) against the running
stack: register, add a client, create an invoice due 10 days ago, send it (one email in
Mailpit), open the public link, run the scheduler once (exactly one reminder email), run it again
(no duplicate), check the dashboard, mark the invoice paid and check the dashboard again. It uses
fake `@example.com` addresses only and exits with an error if any step fails.

Clients: `GET POST /v1/clients`, `GET PATCH DELETE /v1/clients/{id}`. `DELETE` archives the
client (it is hidden from the list unless `?include_archived=true`); clients are never deleted.
Every query is scoped to the logged-in user: another user's id returns **404**, exactly like an
id that does not exist.

Invoices: `GET POST /v1/invoices` (filter with `?status=draft|sent|paid|overdue`),
`GET PATCH /v1/invoices/{id}` (only a draft can be edited). Money is stored as integer minor
units plus an ISO 4217 code, never as floating point: send `unit_price_cents` as a JSON integer
(`1210` = 12.10 EUR) and `quantity` as a string (`"1.5"`). The server computes every line amount
(rounded half-up) and the total (sum of the lines). Numbers run per user and per year:
`INV-2026-0001`, `INV-2026-0002`, … See [ADR 0007](docs/adr/0007-money-and-invoice-numbers.md).

Sending and reminders: `POST /v1/invoices/{id}/send` emails the client a private link and
schedules four reminders (3 days before the due date, on it, 3 and 7 days after, each at
09:00 UTC). Sending twice returns 409; the database's `UNIQUE (invoice_id, kind)` makes a second
set of reminders impossible. If the email cannot be sent, the response is 502 and the invoice
stays a draft. `/mark-paid` and `/pause` cancel the reminders not yet sent; `/resume` restores
those still in the future. The client opens `GET /v1/public/invoices/{token}` without logging
in. See [ADR 0008](docs/adr/0008-email-delivery.md) and
[ADR 0009](docs/adr/0009-reminder-lifecycle.md).

Reminder worker and scheduler (one image, `apps/worker/Dockerfile`, two services):

- The **scheduler** runs every 15 minutes. It marks sent invoices past their due date as
  `overdue`, locks due reminders with `SELECT … FOR UPDATE SKIP LOCKED`, queues them and, after
  the commit, pushes their ids onto the Redis list `paynudge:reminders`.
- When several reminders of one invoice are due at once (an invoice sent late, or after an
  outage), only the **latest** is sent and the older ones are cancelled, so a client never gets
  a burst of emails.
- The **worker** takes an id, locks the reminder row with `SELECT … FOR UPDATE`, and sends only
  while it is still `queued`. A duplicate queue message therefore never sends a second email.
- A failed send is retried after 5, 10, 20 and 40 minutes. After 5 attempts the reminder is
  `failed` and the error type is recorded.

See [ADR 0010](docs/adr/0010-reminder-worker-and-latest-due-rule.md). To run the scheduler once
now instead of waiting:

```bash
docker compose -f deploy/local/docker-compose.yml run --rm scheduler --once
```

Dashboard: `GET /v1/dashboard` returns the outstanding total of sent and overdue invoices (one
line per currency, never converted), the number of overdue invoices and the number of reminders
sent.

Web app (`apps/web`, Next.js): <http://localhost:3000>. Register or log in to reach the
dashboard (outstanding total per currency, overdue invoices, reminders sent). Add, edit and
archive clients; create an invoice with line items, then Send, Mark paid, Pause or Resume
reminders on its page. The client opens the link in the email, `/i/<token>`, without an account.
Prices are typed with a dot ("12.50") and turned into integer minor units by the web server;
totals are calculated by the API
([ADR 0012](docs/adr/0012-invoice-pages-money-input-and-public-page.md)). The
browser talks only to the Next.js server, which calls the API over the Compose network. The
login tokens live in `HttpOnly`, `SameSite=Lax` cookies that page scripts cannot read; an
expired access token is renewed with the refresh token before the page renders. Forms are
Server Actions, which Next.js accepts only from the same origin. See
[ADR 0011](docs/adr/0011-web-front-end-and-session-cookies.md).

Prometheus metrics are served on port 9100 inside the Compose network only
([ADR 0004](docs/adr/0004-metrics-on-internal-port.md)).
Local passwords are generated on first run and never committed
([ADR 0003](docs/adr/0003-local-secrets-generated-by-make.md)).

## Continuous integration

Every pull request to `main` runs [`.github/workflows/pr.yml`](.github/workflows/pr.yml). Each
job calls the same `make` target you run locally, so a red check can be reproduced in WSL
([ADR 0014](docs/adr/0014-ci-reuses-the-makefile-and-pinned-tools.md)):

| Job | Command | Fails when |
|---|---|---|
| `lint` | `make lint` | an action is not pinned to a commit SHA, a workflow lacks least-privilege `permissions`, actionlint/shellcheck, ruff, ESLint or tsc report an error |
| `test` | `make config`, `make test` | the Compose file is invalid, a test fails, or API coverage drops below 70% |
| `build` | `make build`, `make scan-images`, `make sbom` | one of the three runtime images does not build (nothing is pushed), or Trivy finds a CRITICAL vulnerability **that has a fix** in one of them (HIGH is reported; the Syft SBOMs and Grype's scan of them are reports only) |
| `secrets` | `make scan-secrets` | Gitleaks finds a secret in the pull request's commits or anywhere in the history |
| `dockerfile` | `make scan-dockerfiles` | Hadolint reports an error-level issue in a Dockerfile |
| `deps` | `make scan-deps` | Trivy finds a CRITICAL vulnerability **that has a fix** in `uv.lock` or `package-lock.json` (HIGH is reported, not blocking) |
| `iac` | `make scan-config` | Trivy finds a HIGH or CRITICAL misconfiguration in a Dockerfile or the Terraform code (later Ansible) |

`make scan` runs all four source checks locally, with the same pinned tool images as CI
(about 3.5 minutes the first time; reports in `reports/`, which Git ignores). After `make build`,
`make scan-images` and `make sbom` run the image checks of the `build` job; the images are saved
as tar files in `~/.cache/paynudge/images` and the scanners read those, so no scanner gets the
Docker socket. The first `make sbom` downloads Grype's database (about 3.6 GB unpacked, a few
minutes). Each CI job also puts its report in the job summary and uploads `reports/` as an
artifact for 14 days (the `build` job's artifact includes the three SBOMs). The failure policy,
how to fix or accept a finding, and what is not covered (Docker Compose files) are in
[ADR 0015](docs/adr/0015-security-gates-and-failure-policy.md). The drill
[INC-001](docs/incidents/INC-001-vulnerable-base-image.md) shows the image gate at work: a pull
request that moved the worker to an old base image was blocked by the `build` check, and the fix
passed.

The workflow token can only read the repository, and no AWS credentials exist in GitHub (the release
signs in through OIDC; see Releases).
Repository settings that are not in code are listed in
[docs/runbooks/github-settings.md](docs/runbooks/github-settings.md).

## Releases

Every merge to `main` runs [`.github/workflows/release.yml`](.github/workflows/release.yml)
([ADR 0016](docs/adr/0016-release-pushes-the-scanned-image.md)). There is no other way to publish
an image:

1. **`scan (api)`, `scan (worker)`, `scan (web)`**, in parallel. Each runs the same targets as the
   pull-request `build` job for one image, tagged with the full 40-character commit SHA:
   `make build`, `make scan-images` (the Trivy gate), `make sbom` (Syft, then Grype, report only).
   Each uploads its SBOM as the artifact `sbom-paynudge-<name>` (SPDX JSON, kept 90 days), so every
   release run has exactly three SBOM artifacts. Only when the gate and the SBOM passed does it
   hand the saved image tar to the next job.
2. **`push (api)`, `push (worker)`, `push (web)`**, only after all three scans passed. Each signs in to AWS through GitHub OIDC as the role
   `paynudge-github-actions`, which trusts only this repository's `main` branch and may only push to
   the three PayNudge ECR repositories ([ADR 0020](docs/adr/0020-github-oidc-role-and-ses-from-containers.md)).
   No AWS key is stored anywhere. Each job loads the tar that was scanned (no rebuild), checks its
   image ID, pushes one tag to Amazon ECR, and checks that ECR holds the same image
   ([ADR 0021](docs/adr/0021-release-pushes-to-ecr-through-oidc.md)).
3. **`deploy`**, only after all three pushes passed
   ([ADR 0027](docs/adr/0027-deploy-workflow-and-smoke-test.md)). It calls
   [`deploy.yml`](.github/workflows/deploy.yml) with the same commit SHA: in the GitHub environment
   `prod` (`main` only) it signs in as the role `paynudge-github-deploy`, runs `deploy.sh` on the server
   through Systems Manager, and then tests the live site from outside: `/healthz`, a login and one
   authenticated call. Any failure turns the run red. The same workflow, started by hand, deploys any
   release by its full SHA, or rolls back with `previous`
   ([rollback.md](docs/runbooks/rollback.md)).

Images: the ECR repositories `paynudge/api`, `paynudge/worker` and `paynudge/web` in
`ap-southeast-1`, each tagged only with the full commit SHA (never `latest`). The tags are immutable.
The repositories are private: the EC2 instance pulls with its instance role. The push jobs need
the repository secret `AWS_ROLE_ARN`
([github-settings.md, step 5](docs/runbooks/github-settings.md#step-5--the-aws-role-for-the-release-phase-3-before-merging-release-to-ecr)).
It is a secret only so that the public logs never show the account ID. The deploy job needs the
environment `prod` and its four secrets
([step 6](docs/runbooks/github-settings.md#step-6--the-prod-environment-for-deployments-phase-5-before-merging-deploy-workflow)).

Until Phase 3, releases went to GHCR. Those packages stay public with their old tags
(`ghcr.io/abdullahsheikh8873/paynudge-api` and so on), but get no new images.

First release: run #1 on 2026-12-09, for commit `8afecbe`, was green in 2 min 41 s (six jobs, nine
artifacts: three SBOMs, three report sets, three image tars). Each package then held exactly one
tag, that commit's full SHA. The red path, a failing scan that stops the push, has not run on
`main` yet. Evidence: [docs/evidence/p2/pr4-release-evidence.md](docs/evidence/p2/pr4-release-evidence.md).
Runs #2 and #3 were green too, each with three SBOM artifacts, and each package now holds exactly
the three commit SHAs, no `latest` ([pr7-release-checks.txt](docs/evidence/p2/pr7-release-checks.txt)).

**Every merge to `main` publishes three new images**, including merges of documentation and of
Dependabot pull requests.

The pull-request badge at the top shows the newest pull-request run on any branch (the `pr`
workflow never runs on `main` itself); the release badge shows the newest release run on `main`.

A pull request cannot run this workflow. Reproduce its scan part locally with
`make build scan-images sbom IMAGE_NAMES=api IMAGE_TAG=$(git rev-parse HEAD)`.

## Dependency updates

[`.github/dependabot.yml`](.github/dependabot.yml) asks Dependabot every Monday for updates of
the Python packages (`apps/api`, uv), the npm packages (`apps/web`), the base images of the three
Dockerfiles, the images in `deploy/local/docker-compose.yml`, and the GitHub Actions. Minor and
patch updates come as one pull request per ecosystem; a major update comes on its own. A release
must be 7 days old before it is proposed. Some updates are held back on purpose (Python stays on
3.12, Node.js on 26, PostgreSQL on 19, uv is moved by hand); the reasons are in
[ADR 0017](docs/adr/0017-dependency-updates-with-dependabot.md). Dependabot pull requests run the
same seven checks as any other, without secrets, and are merged by hand with **Rebase and
merge**: see [docs/runbooks/github-settings.md](docs/runbooks/github-settings.md#handling-a-dependabot-pull-request).

## Infrastructure (Terraform)

`infra/terraform/bootstrap` creates the S3 bucket for Terraform state (versioned, encrypted,
public access blocked, TLS only) and the role that GitHub Actions assumes through OIDC, from the
`main` branch of this repository only, to push images to ECR
([ADR 0020](docs/adr/0020-github-oidc-role-and-ses-from-containers.md)), and a second role for the
deploy job, which can only run the SSM document `paynudge-deploy` on the app server
([ADR 0026](docs/adr/0026-deploy-role-and-ssm-document.md)); `infra/terraform/envs/prod` keeps its state in that bucket with
S3's native lock file (`use_lockfile = true`, no DynamoDB). Region `ap-southeast-1` only; every
resource carries the Phase 0 tags `project = paynudge`, `env = prod`, `owner = abdullah-sheikh`
and `managed-by = terraform`. Credentials come from the
environment (`AWS_PROFILE` after `aws login`), never from a file, and no access keys are used.
Why: [ADR 0018](docs/adr/0018-terraform-state-and-bootstrap.md). The owner applies it by hand
with [docs/runbooks/terraform-bootstrap.md](docs/runbooks/terraform-bootstrap.md);
`make tf-check` (fmt and validate) never touches AWS.

`infra/terraform/envs/prod` describes the whole environment
([ADR 0019](docs/adr/0019-prod-environment.md)): a VPC with one public subnet and **no NAT
Gateway**; a security group with 80 and 443 open and 22 from the owner's IP only; one EC2
`t3.small` (Amazon Linux 2023, encrypted 30 GB gp3, IMDSv2 required) with an Elastic IP and an
instance role (SSM, ECR pull, `/paynudge/prod/*` parameters, backup upload, email through SES); three ECR
repositories with immutable tags and scan on push; a versioned, encrypted backup bucket whose
objects expire after 30 days; and the SES identities. It costs about 26 USD a month with the
instance running and about 6 to 7 USD while it is stopped. The owner's IP, SSH public key and
email addresses go in `terraform.tfvars`, which Git ignores. Create, operate and destroy it with
[docs/runbooks/terraform-prod-environment.md](docs/runbooks/terraform-prod-environment.md).

## Server configuration and deployment (Ansible)

[`infra/ansible`](infra/ansible) configures the EC2 instance over SSH from the owner's machine
([ADR 0023](docs/adr/0023-ansible-server-setup-and-deploy-script.md)): Docker from Amazon Linux,
the Docker Compose plugin pinned by version and SHA-256, Docker log rotation, 2 GB of swap, the
system user `paynudge`, `/opt/paynudge` with the production Compose file and Caddyfile, and
`paynudge.service`, which starts the stack on every boot. `deploy.sh <git SHA>` runs on the server
with the instance role only: it reads the secrets from SSM Parameter Store, writes `.env` with mode
`0600`, pulls the release from ECR, and starts or updates the stack. The inventory with the Elastic
IP is ignored by Git. The owner runs the playbook and the first deployment with
[docs/runbooks/first-deploy.md](docs/runbooks/first-deploy.md).

Rollback ([ADR 0025](docs/adr/0025-rollback-from-recorded-releases.md)): the server records the last two
releases that became healthy, and `deploy.sh previous` goes back to the right one, whether the last
deployment failed or was healthy but bad. Only one deployment runs at a time. Steps and limits (it
cannot cross a database migration): [docs/runbooks/rollback.md](docs/runbooks/rollback.md).

Measured on the live site on 23 and 24 December 2026
([evidence](docs/evidence/p5/phase5-acceptance.md#measured-numbers)):

| Measure | Result | Target |
|---|---|---|
| Merge to live, scans and smoke test included | 4 min 12 s and 4 min 26 s | under 15 min |
| Rollback from GitHub Actions, whole run | 57 s | under 5 min |
| Drill [INC-002](docs/incidents/INC-002-failed-release-rollback.md): site down to deploy job step red | 8 s | none |
| INC-002: rollback started to site back | 29 s | under 5 min |
| INC-002: whole outage, waiting for a person included | 143 s | none |

INC-002 was a release that passed every check but could not start in production, because a required setting
was missing there. The report explains why CI did not see it and what would.

Hardening and backups ([ADR 0024](docs/adr/0024-server-hardening-and-database-backups.md)): sshd
accepts keys only (no password, no root login; a drop-in file checked with `sshd -t` and reloaded,
not restarted); `dnf-automatic` installs security updates every day from the newest Amazon Linux
release, with no automatic reboot; Caddy runs as an unprivileged user with no capability. Every
night `backup.sh` dumps PostgreSQL (`pg_dump`, custom format) and uploads it to the backup bucket
under `postgres/YYYY/MM/DD/`; the instance role can upload but not list, read or delete. Redis is
not backed up: it holds only the reminder queue, which the scheduler rebuilds from PostgreSQL. The
owner applies this with
[docs/runbooks/server-hardening-backup.md](docs/runbooks/server-hardening-backup.md) and restores
with [docs/runbooks/restore.md](docs/runbooks/restore.md).

## What this repository will contain

- `apps/` — the API, the reminder worker and scheduler, and the web front end
- `deploy/` — Docker Compose files for local development and production
- `infra/` — Terraform (AWS infrastructure) and Ansible (server configuration)
- `docs/` — specification, architecture, ADRs, runbooks, incident reports and evidence

The full specification is in [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md).

## Contributing locally

The toolchain runs inside WSL Ubuntu (see [ADR 0001](docs/adr/0001-local-toolchain-in-wsl.md)).
Pinned tool versions are listed in [docs/versions.md](docs/versions.md).

```bash
pipx install pre-commit==<version from docs/versions.md>
pre-commit install
pre-commit run --all-files
```

## Licence

[MIT](LICENSE)
