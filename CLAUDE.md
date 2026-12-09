# PayNudge — instructions for AI coding agents

You are helping build **PayNudge**, a university mid-project that must be submitted on **25 December 2026**.
The full specification is `docs/PROJECT_SPEC.md`. Read the relevant phase there before writing code.

---

## Current state

> Update these three lines at the end of every working session.

- **Current phase:** P2 — CI and DevSecOps — PRs 1–4 (#11–#14) merged; release run #1 on `main` (commit `8afecbe`) green in 2 min 41 s, 6 jobs, 9 artifacts; runbook steps 1–3 done (GHCR packages `paynudge-api/worker/web` Public, one tag each = full SHA, no `latest`). PR 5 of 7 (#15) open, awaiting owner review: `ci/p2-dependabot` (`.github/dependabot.yml` for uv, npm, docker, docker-compose, github-actions, weekly, grouped minor+patch, 7-day cooldown, ignore rules; README badges; runbook step 4; ADR 0017; PR 4 results recorded). Every merge to `main` publishes three images.
- **Last completed acceptance criterion:** P2-AC-03 and P2-AC-05 pass for release run #1 (`pr4-release-evidence.md`); P2-AC-04 holds for both workflows. The release red path (a failing scan stops the push) is not demonstrated; the PR half of P2-AC-02 is shown in `pr3-image-gate-fail.txt`, the drill INC-001 is PR 6. P2-AC-01, -02, -06, -07 still open
- **Next task:** runbook step 4 done (five labels, Dependabot alerts and security updates on; owner checks of PR 5 recorded in AI-USAGE, 7/7 green); owner merges PR 5; check the Dependabot tab and the release run after the merge; handle the first Dependabot pull requests one at a time (not part of PR 5); then PR 6 (drills: Gitleaks P2-AC-01 and INC-001 P2-AC-02/07)

---

## What this project is

A small invoicing web application (clients, invoices, automatic payment reminders) used to demonstrate
production DevOps practice on AWS: containers, a CI/CD pipeline with security gates, infrastructure as
code, configuration management, automated deployment, and documentation.

**The grade comes from the engineering, not from the application features.** Prefer a small, correct,
well-documented application over extra features. If a feature is not in `docs/PROJECT_SPEC.md`
Section 3.2, do not build it.

---

## Hard rules

1. **One phase at a time.** Work only on the phase named under "Current state". Do not jump ahead.
   Finish by reporting a table: acceptance criterion ID | pass or fail | evidence.
2. **Never run `terraform apply` or `terraform destroy`.** Never create, modify or delete a cloud
   resource. Write the code, run `terraform plan`, and let the human apply.
3. **Never run `aws` commands that change state** (anything other than `describe`, `list`, `get`).
   Write the command into a script or a runbook and let the human run it.
4. **Never write a secret into a file.** No passwords, tokens, keys, connection strings or account
   numbers — not even as an example. Use `CHANGE_ME` placeholders and reference SSM Parameter Store
   or GitHub variables. Add `.env` to `.gitignore` before the first commit.
5. **Pin every version.** Container base images by digest, GitHub Actions by commit SHA, Terraform
   providers and modules by exact version, Python and npm dependencies by lock file. Record each one
   in `docs/versions.md` as you add it.
6. **No `latest` tags.** Images are tagged with the full git SHA.
7. **Small commits.** One concern per commit, Conventional Commit messages
   (`feat:`, `fix:`, `ci:`, `infra:`, `docs:`, `test:`, `chore:`).
8. **Run the checks after every change** and show the output: `make test`, `make lint`,
   `terraform validate`, `docker compose config`.
9. **Explain before adding.** If you want to introduce a tool, library or AWS service that is not
   already in the specification, explain in two or three sentences what it does and why, and wait
   for approval. Do not add an AWS service that costs money.
10. **Stop and ask** when the specification is unclear, contradicts reality, or when a tool it names
    has been deprecated. Do not silently change scope.
11. **Cost safety.** Never propose EKS, a NAT Gateway, a load balancer, RDS, Fargate or any managed
    service beyond those listed in the specification. The budget for the whole project is about
    20 USD.
12. **Never force push to `main`** and never rewrite published history.

---

## Explicitly out of scope

Amazon EKS or any managed Kubernetes · payment gateways · tax or currency conversion · PDF invoice
rendering · multi-user teams · mobile apps · multi-region setups · anything in
`docs/PROJECT_SPEC.md` Section 2.3.

---

## Stack

| Area | Tools |
|---|---|
| Application | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2; Next.js (TypeScript) |
| Data | PostgreSQL 16+, Redis 7+ |
| Email | Mailpit locally, Amazon SES in production |
| Containers | Docker, BuildKit, Docker Compose v2, Caddy as reverse proxy |
| CI/CD | GitHub Actions |
| Security | Gitleaks, Trivy (fs, config, image), Syft, Grype, Hadolint |
| Cloud | AWS: EC2, ECR, S3, SSM Parameter Store, SSM Session Manager, SES, IAM with OIDC |
| IaC | Terraform (S3 backend, `use_lockfile = true`), Ansible |
| Stretch only | OpenTelemetry, Prometheus, Grafana, Loki; kind, Helm, Argo CD, Kyverno (local) |

---

## Repository map

```
apps/api  apps/worker  apps/web
deploy/local  deploy/prod
infra/terraform/{bootstrap,envs/prod}  infra/ansible
.github/workflows/{pr,release,terraform}.yml
docs/{PROJECT_SPEC.md,architecture,adr,runbooks,incidents,evidence,AI-USAGE.md,versions.md}
```

---

## Commands

```bash
make up          # start the local stack (docker compose)
make down        # stop it
make logs        # tail all service logs
make seed        # create a demo user with sample data
make test        # pytest with coverage
make lint        # check-pins + actionlint, then ruff + eslint
make build       # build the api, worker and web runtime images (no push)
make e2e         # end-to-end: create overdue invoice, run scheduler, assert one email in Mailpit
make scan        # gitleaks + trivy fs + trivy config + hadolint locally (as the CI security jobs)
make scan-images # after make build: trivy image on saved image tars (gate of the CI build job)
make sbom        # after make build: syft SPDX JSON per image, then grype on each SBOM (report only)
```

Mailpit UI: <http://localhost:8025> · Web: <http://localhost:3000> · API docs: <http://localhost:8000/docs>

---

## Non-negotiable implementation details

These are the points the examiner will probe. Get them exactly right.

- **Idempotent reminders.** `reminders` has a unique constraint on `(invoice_id, kind)`. The worker
  opens a transaction, takes `SELECT ... FOR UPDATE` on the row, returns early if the status is
  already `sent` or `cancelled`, sends, marks `sent`, then commits. A duplicate queue message must
  never produce a second email.
- **Money.** Integer minor units (cents) plus an ISO 4217 currency code. Never floating point.
- **Tenant scoping.** Every query filters by the authenticated `user_id`. Requesting another user's
  object by id returns 404, not 403.
- **Public token.** `secrets.token_urlsafe(32)`. Not a UUID, not sequential.
- **Migrations.** Alembic, run by a dedicated one-shot container before the API starts. Never on
  application start-up.
- **Containers.** Multi-stage builds, a non-root user, no build toolchain in the final stage,
  a `.dockerignore` per service, and a health check.
- **Logs.** JSON to stdout. Never log a password, token, or full email body.
- **`/metrics`** must not be reachable from the public internet.

---

## Definition of done for every phase

- [ ] Every acceptance criterion of the phase passes, with evidence saved in `docs/evidence/pN/`
- [ ] Merged to `main` through a pull request with all checks green
- [ ] `gitleaks detect` is clean
- [ ] New versions recorded in `docs/versions.md`
- [ ] README and any affected runbook updated; new decisions written as ADRs
- [ ] One entry appended to `docs/AI-USAGE.md`
- [ ] The three "Current state" lines at the top of this file updated

---

## How to start a session

Ask the human which phase to work on, then:

1. Read that phase in `docs/PROJECT_SPEC.md` and list its acceptance criteria.
2. Propose a short plan: the files you will create or change. **Wait for approval.**
3. Implement in small commits, running the checks after each step.
4. Finish with the acceptance-criteria table and tell the human exactly which manual steps are left
   for them (anything involving AWS state, passwords, approvals, screenshots or the demo video).
