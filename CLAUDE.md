# PayNudge — instructions for AI coding agents

You are helping build **PayNudge**, a university mid-project that must be submitted on **25 December 2026**.
The full specification is `docs/PROJECT_SPEC.md`. Read the relevant phase there before writing code.

---

## Current state

> Update these three lines at the end of every working session.

- **Current phase:** P5 — continuous deployment, rollback and incident drill. Plan approved 2026-12-22, six PRs: (1) `deploy.sh previous`, `release.current`/`release.previous`, lock, `make deploy-test`, `docs/runbooks/rollback.md`, ADR 0025, merged as #35; the owner tested it on the server on 2026-12-22 (second playbook run `changed=0`; first deploy 41 s, rollback 36.5 s, forward again 34 s; raw output in `~/paynudge-evidence`, redacted copy due in PR 6); (2) bootstrap Terraform: role `paynudge-github-deploy` (trusts the `prod` environment and `refs/heads/main`) and SSM document `paynudge-deploy`, ADR 0026, merged as #36, applied by the owner on 2026-12-22 (plan after apply: No changes) and tested (server Online, `Release=latest` refused with `InvalidParameters`, live release redeployed with `Success`); (3) `deploy.yml` (reusable and manual), called by `release.yml`, with `ssm-deploy.sh` and `smoke-test.sh`, ADR 0027, merged as #37 on 2026-12-23 and verified by the owner (merge to live 4 min 12 s; rollback run with `previous` 57 s; forward again); (4) INC-002 bad release (runbook `docs/runbooks/inc-002-drill.md`): the API required `SUPPORT_EMAIL` in production and `deploy/prod` did not set it, on purpose; merged as #38 on 2026-12-24, drill done by the owner (UTC: merged 10:07:24, site down 10:11:12, first red 10:11:20, rollback started 10:13:06, site back 10:13:35; outage 143 s, rollback 29 s; runs 51562221258 and 51563177200); (5) its revert plus a footer on every page (branch `fix/inc-002-revert`), **nothing else may be merged before it is live**; (6) evidence. Owner's decisions: a dedicated smoke-test user on the live site (password in the `prod` environment secrets); the instance keeps running until 28 December; INC-002 runs on the live site, backup first; no approval step on the `prod` environment. **No database migration and no change to `deploy/prod` before the submission** (a rollback cannot cross a migration, ADR 0025). Phase 4 history: P4 is complete, PR 6 (#34) merged. Phase 4 plan PRs 1 (#24, OIDC role, ADR 0020) and 2 (#25, release to ECR, ADR 0021) are merged; release run #10 pushed one image per ECR repository, tagged with the full SHA only, single manifest (ADR 0021 open question closed: "keep 20" means 20 releases). PR 3 (#26, `deploy/prod` Compose, Caddyfile, `.env.example`, local test, ADR 0022) merged. PR 4 (#30: Ansible base, `deploy.sh`, `paynudge.service`, Let's Encrypt staging first, `gw_priority` removed for Amazon Linux's Docker 25, runbook `docs/runbooks/first-deploy.md`, ADR 0023) merged; the owner deployed it on 2026-12-17 (production certificate, SES email and reminder, reboot, `.env` and ports checked; evidence PR #32 merged). PR 5 (SSH keys only through `sshd_config.d/00-paynudge.conf` checked with `sshd -t`/`sshd -T` and reloaded; `dnf-automatic` security-only with `/etc/dnf/vars/releasever = latest` (owner's decision 2026-12-21: the locked AMI release gets no fixes) and no automatic reboot; Caddy as UID 10002 with no capability and a one-shot `caddy-volumes` chown; `backup.sh` + `paynudge-backup.timer` 19:00 UTC `Persistent=true`, PutObject only with `--if-none-match`; `make backup-test`; runbooks `server-hardening-backup.md` and `restore.md`; ADR 0024), PR #33, merged; the owner applied it to the server from the PR branch and tested it on 21-22 December 2026 (second playbook run `changed=0`, SSH password and root login refused, Caddy as UID 10002 with the same certificate, dnf-automatic run and reboot, first backup in S3, three `AccessDenied` for the instance role, restore drill). PR 6 (branch `docs/p4-evidence`): Phase 4 evidence and acceptance table, Phase 3 table updated. History: PR 1 (#19, bootstrap state bucket and empty `envs/prod`, ADR 0018) merged; the owner has applied the bootstrap. Phase 3 PR 2 (#20) and the fix PR #22 merged; the owner has applied `envs/prod` (36 resources, the plan shows "No changes"). Evidence PR #23 merged (`docs/evidence/p3/phase3-acceptance.md`). Remaining P3 work and P4 are planned as six PRs (approved 2026-12-17): (1) `ses:SendEmail`, metadata hop limit 2 and the GitHub OIDC role, ADR 0020, merged and applied by the owner (bootstrap 3 added; `envs/prod` destroyed, 36, and re-applied, 36, then "No changes"; new Elastic IP, SES verified again; raw output kept outside the repo in `~/paynudge-evidence`); (2) release to ECR through the OIDC role, ADR 0021, merged as #25 (repository secret `AWS_ROLE_ARN` set, `docs/runbooks/github-settings.md` step 5); release run #10 pushed the images to ECR; (3) `deploy/prod` Compose and Caddy; (4) Ansible base and `deploy.sh`; (5) hardening and backup; (6) P4 evidence. Owner's decisions: Amazon's `docker` package instead of Docker's official repository; no `logrotate` (Docker's own log rotation); P3-AC-07 deferred until after Phase 5. `envs/prod` has the VPC with one public subnet (no NAT Gateway), the security group (80/443 open, 22 from the owner's /32), EC2 `t3.small` AL2023 with Elastic IP and instance role, three ECR repositories, the backup bucket and SES identities; ADR 0019; runbook `docs/runbooks/terraform-prod-environment.md`; owner values in the gitignored `terraform.tfvars`. Region `ap-southeast-1` only; Phase 0 `default_tags`.
- **Last completed acceptance criterion:** P4-AC-01..06, all Pass with evidence: `docs/evidence/p4/phase4-acceptance.md`. Done early for Phase 6 by the owner on 2026-12-21: P6-AC-01 (dated backup object in S3) and P6-AC-02 (restore drill: RTO 346 s, RPO about 9 minutes), evidence in `docs/evidence/p6/`. P3: P3-AC-01, 03, 04, 05 and 06 Pass, table in `docs/evidence/p3/phase3-acceptance.md`. Pending: P3-AC-02 (only the Tag Editor view between a destroy and the next apply; capture it at the final teardown) and P3-AC-07 (plan comment, deferred until after Phase 5)
- **Next task:** the owner merges Phase 5 PR 5 before anything else and checks the footer on the live site (P5-AC-01). Then PR 6: `docs/incidents/INC-002-failed-release-rollback.md` from the measured times, the acceptance table, the screenshots, a redacted copy of the PR 1 server test in `docs/evidence/p5/`, and the owner's own lines in the PR 1 entry of `docs/AI-USAGE.md`. The backup timer fired by itself on two nights (checked by the owner on 2026-12-23, Phase 6 task 1). Still to check by the owner: the t3.small and gp3 prices (`docs/versions.md`)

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
