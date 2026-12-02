# PayNudge — Project Specification and Build Plan

**Course mid-project | DevOps Engineering (Job-Ready Track, Syllabus 2026)**
**Cloud: AWS** (the course syllabus uses Azure; the instructor approved AWS as a substitute)
**Submission deadline: 25 December 2026** (hard limit 28 December)
**Document version: 1.0 — 3 December 2026**

---

## 0. How to use this document

This file is the single source of truth for the project. It is written for two readers:

1. **The engineer (project owner).** Follow Section 6 day by day.
2. **An AI coding agent (Claude Code).** Read `CLAUDE.md` first, then the current phase in Section 6.

Rules of precedence:

- If this document and any other guide disagree, **this document wins**.
- If this document is silent, pick the **simplest option that satisfies the requirements**, and write it down in `docs/adr/`.
- If a requirement here is impossible or outdated (a deprecated tool, a changed API), **stop and ask the owner**. Do not silently change scope.

Conventions used:

| Marker | Meaning |
|---|---|
| **MUST** | Mandatory. A phase is not complete until every MUST is satisfied. |
| **SHOULD** | Strongly recommended. Skipping it requires one line of justification in an ADR. |
| **STRETCH** | Optional. Only after all MUSTs of every phase are done. |
| `FR-xx` | Functional requirement (what the application does). |
| `NFR-xx` | Non-functional requirement (quality attribute). |
| `SEC-xx` | Security control. |
| `Pn-AC-xx` | Acceptance criterion for phase *n*. This is the phase checklist. |
| *estimate* | A number that must be verified before you rely on it (prices, durations). |

---

## 1. Executive summary

### 1.1 The problem

Freelancers and small agencies lose money to late payments. Chasing clients by hand is awkward, inconsistent and easy to forget. Existing invoicing products are heavy and priced for accountants, not for a solo freelancer who needs one thing: **the client should be reminded politely, automatically, until the invoice is paid.**

### 1.2 The product

**PayNudge** is a small web application where a freelancer creates clients and invoices, shares a public invoice link, and lets the system send scheduled reminder emails before and after the due date until the invoice is marked paid.

### 1.3 Why this project

The application is deliberately small. **The graded deliverable is the engineering around it**: containers, a CI/CD pipeline with security gates, infrastructure as code, automated deployment to AWS, documentation and a demo.

### 1.4 What the course requires, and where this project delivers it

The syllabus defines the Week 18 mid-project as *"Build + CI/CD + Docker + security checks (report + demo)"*, assessed on the deliverables in the left column:

| Course requirement | Delivered by |
|---|---|
| Fully working CI/CD pipeline with DevSecOps checks | Phase 2 (`.github/workflows/`) |
| Live deployment on the cloud | Phase 4 and 5 (AWS EC2, HTTPS, automated deploy) |
| Production-quality README with architecture diagram | Phase 7 (`README.md`, `docs/architecture/`) |
| 3–5 minute demo video | Phase 7 (script in Section 13.3) |
| Updated resume and LinkedIn profile featuring the project | Phase 7 (Section 13.5) |
| Documented use of AI tools | `docs/AI-USAGE.md`, maintained from day 1 |
| Incident handling and RCA skills | `docs/incidents/` — two deliberate incidents (Phases 2 and 5) |

---

## 2. Scope

### 2.1 In scope (MUST)

- A working PayNudge MVP: authentication, clients, invoices, public invoice page, automatic reminders.
- Multi-stage, non-root Docker images for every service, and a one-command local environment with Docker Compose.
- A GitHub Actions pipeline with DevSecOps gates: secret scanning, dependency and image scanning, SBOM generation, Dockerfile linting, and a severity-based failure policy.
- AWS infrastructure defined in Terraform with remote state.
- Server configuration with Ansible.
- Automated deployment from the pipeline to AWS, with a documented rollback.
- Documentation: README, architecture diagram, ADRs, runbooks, two incident reports, AI-usage log.
- A 3–5 minute demo video.

### 2.2 Stretch (only if ahead of schedule)

- Observability stack on the server: OpenTelemetry Collector, Prometheus, Grafana, Loki, with two dashboards and two alerts.
- A local Kubernetes demo: `kind` cluster, Helm chart, Argo CD, one Kyverno policy. This is **local only** and is preparation for the Week 36 capstone.

### 2.3 Out of scope (do not build)

- Amazon EKS or any managed Kubernetes cluster. *(Cost: the EKS control plane alone is $0.10 per hour, about $73 per month, before a single node. It is also outside the Week 18 syllabus scope — Kubernetes begins in Week 19.)*
- Online card payments or any payment gateway integration.
- Taxes, currency conversion, accounting exports, PDF invoice rendering.
- Teams, roles, or multiple users per account.
- Native mobile applications.
- Multi-region or multi-account AWS setups.

### 2.4 Deliberate trade-offs (write each as an ADR)

| Decision | Reason | What production would do instead |
|---|---|---|
| Single EC2 instance running Docker Compose | Fits 22 days and a student budget | EKS or ECS with autoscaling across AZs |
| PostgreSQL as a container on an EBS volume | Free; also enables a visible backup/restore demo | Amazon RDS Multi-AZ with automated backups |
| Redis list as the job queue | One container; no extra AWS service | Amazon SQS with a dead-letter queue |
| Single public subnet, no NAT Gateway | A NAT Gateway costs about $33 per month | Private subnets with NAT per AZ |
| `sslip.io` hostname for TLS | Free valid certificate without buying a domain | A real domain in Route 53 with ACM |

---

## 3. Product specification

### 3.1 Users

| Persona | Description | Goal |
|---|---|---|
| Freelancer | Solo developer, designer or writer with a handful of clients | Get paid on time without awkward follow-ups |
| Client | Receives the invoice and reminders; never logs in | See what is owed and by when |
| Operator (you) | Runs the platform | Keep it secure, deployable, observable and cheap |

### 3.2 User stories (MVP)

| ID | Story | Priority |
|---|---|---|
| US-01 | As a freelancer, I can register and log in with email and password. | MUST |
| US-02 | As a freelancer, I can add, edit and archive clients. | MUST |
| US-03 | As a freelancer, I can create an invoice with line items, currency and a due date. | MUST |
| US-04 | As a freelancer, I can send an invoice, and the client receives an email containing a public link. | MUST |
| US-05 | As a client, I can open that link and view the invoice without an account. | MUST |
| US-06 | As a freelancer, reminders are sent automatically 3 days before the due date, on the due date, and 3 and 7 days after. | MUST |
| US-07 | As a freelancer, I can mark an invoice as paid, which cancels its pending reminders. | MUST |
| US-08 | As a freelancer, I can see a dashboard with outstanding total, overdue count and reminders sent. | SHOULD |
| US-09 | As a freelancer, I can pause reminders for a single invoice. | SHOULD |
| US-10 | As a freelancer, I can choose a friendly or firm reminder tone. | STRETCH |

### 3.3 Functional requirements

| ID | Requirement |
|---|---|
| FR-01 | Passwords MUST be hashed with Argon2id or bcrypt. Sessions use a short-lived JWT access token (15 minutes) plus a refresh token. |
| FR-02 | Every query MUST be scoped to the authenticated user. A user MUST NOT be able to read another user's data by changing an id. |
| FR-03 | Invoice numbers MUST be unique per user and sequential, for example `INV-2026-0007`. |
| FR-04 | Monetary amounts MUST be stored as integer minor units (cents) with an ISO 4217 currency code. Never floats. |
| FR-05 | Allowed invoice status transitions: `draft → sent`, `sent → paid`, `sent → overdue`, `overdue → paid`. Any other transition MUST be rejected. |
| FR-06 | Sending an invoice MUST generate a public token with at least 128 bits of randomness (`secrets.token_urlsafe(32)`). |
| FR-07 | Sending an invoice MUST create one `reminders` row per configured offset (−3 days, 0, +3 days, +7 days from the due date). |
| FR-08 | A scheduler MUST run at least every 15 minutes and enqueue reminders whose `scheduled_for` is in the past and whose status is `pending`. |
| FR-09 | Each reminder MUST be sent at most once, even if its queue message is delivered twice. |
| FR-10 | Marking an invoice paid or paused MUST set its pending reminders to `cancelled`. |
| FR-11 | A failed send MUST be retried. After 5 attempts the reminder is marked `failed` and the error is recorded. |
| FR-12 | The API MUST expose `GET /healthz` (process is alive) and `GET /readyz` (database and queue reachable). |
| FR-13 | The API MUST expose `GET /metrics` in Prometheus format, and it MUST NOT be reachable from the public internet. |
| FR-14 | Email delivery MUST be pluggable through configuration: SMTP to Mailpit locally, Amazon SES in production. |
| FR-15 | All configuration MUST come from environment variables. No secret may be committed to the repository. |

### 3.4 Non-functional requirements

| ID | Requirement | Verified in |
|---|---|---|
| NFR-01 | The local stack starts from a clean clone with a single command and is usable within 2 minutes. | P1 |
| NFR-02 | Every container image is under 300 MB and runs as a non-root user. | P1 |
| NFR-03 | The pull-request pipeline finishes in under 10 minutes *(estimate; record the real figure)*. | P2 |
| NFR-04 | A merge to `main` reaches the live site automatically in under 15 minutes, with no manual SSH. | P5 |
| NFR-05 | No long-lived AWS access keys exist in GitHub or on any developer machine. | P3 |
| NFR-06 | The site is served over HTTPS with a valid certificate. | P4 |
| NFR-07 | The entire AWS environment can be destroyed and rebuilt from Terraform with one documented command sequence. | P3 |
| NFR-08 | A database backup can be restored, and the restore has been timed at least once. | P6 |
| NFR-09 | Rolling back to the previous release takes under 5 minutes and is documented in a runbook. | P5 |
| NFR-10 | Total AWS spend for the whole project stays under 20 USD *(estimate; monitor with AWS Budgets)*. | P3 onward |

### 3.5 Data model

```
users
  id (uuid, pk), email (unique, citext), password_hash, name, business_name,
  created_at

clients
  id (uuid, pk), user_id (fk → users), name, email, company,
  archived_at (nullable), created_at
  index: (user_id, archived_at)

invoices
  id (uuid, pk), user_id (fk), client_id (fk),
  number (text), currency (char(3)), total_cents (bigint),
  issue_date (date), due_date (date),
  status (enum: draft|sent|paid|overdue), paused (bool, default false),
  public_token (text, unique), sent_at, paid_at, created_at
  unique: (user_id, number)
  index: (status, due_date)

line_items
  id (uuid, pk), invoice_id (fk, on delete cascade),
  description, quantity (numeric), unit_price_cents (bigint), position (int)

reminders
  id (uuid, pk), invoice_id (fk, on delete cascade),
  kind (enum: before_3d|due|after_3d|after_7d),
  scheduled_for (timestamptz),
  status (enum: pending|queued|sent|cancelled|failed),
  attempts (int, default 0), sent_at, last_error
  unique: (invoice_id, kind)        -- this is what makes sending idempotent
  index: (status, scheduled_for)
```

Schema changes MUST be managed with Alembic migrations. Migrations run as a dedicated one-shot container before the API starts, never inside the application's start-up code.

### 3.6 API surface (v1)

| Method and path | Purpose | Auth |
|---|---|---|
| `POST /v1/auth/register`, `/login`, `/refresh` | Account and tokens | Public |
| `GET POST /v1/clients`, `GET PATCH DELETE /v1/clients/{id}` | Client management | User |
| `GET POST /v1/invoices`, `GET PATCH /v1/invoices/{id}` | Invoice management | User |
| `POST /v1/invoices/{id}/send` | Create reminders, email the client | User |
| `POST /v1/invoices/{id}/mark-paid`, `/pause`, `/resume` | State transitions | User |
| `GET /v1/dashboard` | Totals for US-08 | User |
| `GET /v1/public/invoices/{token}` | Client-facing invoice view | Public token |
| `GET /healthz`, `/readyz`, `/metrics` | Operations | Internal only |

### 3.7 Reminder processing

```mermaid
flowchart LR
    A["scheduler<br/>every 15 min"] -->|"select pending<br/>scheduled_for <= now()"| B[("postgres<br/>reminders")]
    A -->|"set status=queued<br/>push reminder_id"| C["redis list<br/>paynudge:reminders"]
    C -->|BLPOP| D["worker"]
    D -->|"lock row, check status,<br/>send, mark sent"| B
    D -->|SMTP| E["Mailpit (local)<br/>Amazon SES (prod)"]
    D -->|"after 5 attempts"| F["status = failed<br/>+ last_error"]
```

The idempotency rule, which you will be asked about in the demo:

1. The scheduler selects `pending` reminders that are due, sets them to `queued`, and pushes the reminder id onto a Redis list.
2. The worker pops an id, opens a transaction and locks the row with `SELECT ... FOR UPDATE`.
3. If the row is already `sent` or `cancelled`, the worker does nothing and commits. This is what makes a duplicate delivery harmless.
4. Otherwise it sends the email, sets the row to `sent`, and commits.
5. On failure it increments `attempts`, records `last_error`, and re-queues. At 5 attempts the row becomes `failed`.

The unique constraint on `(invoice_id, kind)` guarantees that a reminder of a given kind can exist only once per invoice.

---

## 4. Architecture

### 4.1 Local development

```mermaid
flowchart TB
    subgraph dev["Developer machine — docker compose"]
        W["web<br/>Next.js :3000"]
        A["api<br/>FastAPI :8000"]
        S["scheduler<br/>loop every 15 min"]
        K["worker<br/>consumes queue"]
        P[("postgres :5432")]
        R[("redis :6379")]
        M["mailpit<br/>UI :8025"]
        MI["migrations<br/>run once, then exits"]
    end
    W --> A
    A --> P
    A --> R
    S --> P
    S --> R
    K --> R
    K --> P
    K --> M
    MI --> P
```

### 4.2 AWS production

```mermaid
flowchart TB
    U["User browser"]
    GH["GitHub Actions<br/>authenticates with OIDC<br/>no stored AWS keys"]

    subgraph aws["AWS region - one public subnet, no NAT Gateway"]
        ECR["Amazon ECR<br/>3 repositories<br/>immutable SHA tags"]
        PS["SSM Parameter Store<br/>SecureString secrets"]
        S3["S3<br/>Terraform state<br/>nightly DB backups"]
        SES["Amazon SES<br/>reminder emails"]

        subgraph EC2["EC2 t3.small - Docker Compose"]
            HOST["deploy.sh / backup.sh<br/>run by the SSM agent"]
            C["Caddy<br/>automatic TLS"]
            W["web"]
            A["api"]
            K["worker"]
            S["scheduler"]
            P[("postgres<br/>EBS volume")]
            R[("redis")]
        end
    end

    U -->|HTTPS 443| C
    GH -->|push images| ECR
    GH -->|ssm send-command| HOST
    HOST -->|pull image by SHA| ECR
    HOST -->|read secrets| PS
    HOST -->|upload dump| S3
    C --> W
    C --> A
    A --> P
    A --> R
    S --> P
    S --> R
    K --> R
    K --> P
    K --> SES
```

Key properties to point out in the demo and in interviews:

- **No SSH from CI.** Deployment uses AWS Systems Manager `SendCommand`, so no private key or password exists in GitHub.
- **No static AWS credentials.** GitHub authenticates with OIDC and assumes a role with a short-lived token.
- **No secrets in Git or in images.** Runtime secrets live in SSM Parameter Store as `SecureString` and are fetched by the instance profile at deploy time.
- **Images are scanned and immutable.** Each image is tagged with the full git SHA; ECR repositories reject tag overwrites.

### 4.3 Deployment pipeline

```mermaid
flowchart LR
    subgraph pr["Pull request — no AWS access"]
        P1["lint<br/>ruff, eslint"] --> P2["unit tests<br/>pytest"] --> P3["gitleaks"] --> P4["hadolint"] --> P5["trivy fs + config"] --> P6["docker build<br/>no push"]
    end
    subgraph main["Merge to main — OIDC role"]
        M1["build images<br/>tag = git SHA"] --> M2["trivy image<br/>fail: CRITICAL with fix"] --> M3["syft SBOM<br/>+ grype"] --> M4["push to ECR"] --> M5["SSM SendCommand<br/>deploy"] --> M6["smoke test<br/>curl /healthz"]
    end
    pr -.->|merge| main
```

---

## 5. Technology stack

Do not freeze versions in this document; they change monthly. **Rule: use the latest stable release at the time you add a tool, pin it exactly, and record it in `docs/versions.md`.**

| Layer | Choice | Notes |
|---|---|---|
| Frontend | Next.js (TypeScript) | `output: "standalone"` for a small image |
| API | Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 | Uvicorn |
| Worker and scheduler | Python, redis-py | Same image as the API, different command |
| Database | PostgreSQL 16+ | Container on an EBS volume |
| Queue | Redis 7+ | Plain list, `BLPOP` |
| Email | Mailpit locally, Amazon SES in production | SES sandbox is sufficient; verify your own addresses |
| Reverse proxy and TLS | Caddy 2 | Automatic Let's Encrypt certificate |
| Containers | Docker, BuildKit, Docker Compose v2 | Multi-stage, non-root, base images pinned by digest |
| CI/CD | GitHub Actions | Third-party actions pinned by commit SHA |
| Secret scanning | Gitleaks | Pre-commit hook and CI |
| Vulnerability scanning | Trivy (filesystem, config, image) | Fail on CRITICAL that has a fix |
| SBOM | Syft (SPDX JSON) + Grype | Uploaded as a build artifact |
| Dockerfile linting | Hadolint | CI |
| Registry | Amazon ECR | Immutable tags, scan on push, lifecycle policy |
| IaC | Terraform 1.10+ | S3 backend with native locking (`use_lockfile = true`) |
| IaC quality | tflint, Trivy config, terraform-docs | CI on pull requests |
| Configuration management | Ansible | Server bootstrap and hardening |
| Observability (stretch) | OpenTelemetry Collector, Prometheus, Grafana, Loki | Same host, separate compose profile |
| Kubernetes (stretch) | kind, Helm, Argo CD, Kyverno | Local only |
| Load testing | k6 | `tests/load/` |

### 5.1 Azure-to-AWS mapping

Keep this table in the README. The instructor and interviewers will ask why the cloud changed.

| Concept | Syllabus (Azure) | This project (AWS) |
|---|---|---|
| Container registry | Azure Container Registry | Amazon ECR |
| CI/CD | Azure DevOps Pipelines | GitHub Actions *(listed in the syllabus as a secondary tool)* |
| Compute | Azure VM / AKS | Amazon EC2 *(EKS deferred to the capstone)* |
| Network | VNet, subnet, NSG | VPC, subnet, security group |
| Secrets | Azure Key Vault | AWS SSM Parameter Store (SecureString) |
| Identity for CI | Service connection (workload identity federation) | GitHub OIDC + IAM role |
| Identity for compute | Managed identity | EC2 instance profile |
| Object storage | Azure Blob Storage | Amazon S3 |
| Email | SendGrid / Communication Services | Amazon SES |
| Cost control | Azure Cost Management | AWS Budgets + Cost Anomaly Detection |

---

## 6. Build plan — 22 days

Today is **3 December**. Submission is **25 December**. The plan leaves 26–28 December as buffer.

| Phase | Days | Dates | Theme |
|---|---|---|---|
| P0 | 2 | Dec 3–4 | Setup and foundations |
| P1 | 5 | Dec 5–9 | Application and containers |
| P2 | 5 | Dec 10–14 | CI and DevSecOps |
| P3 | 2 | Dec 15–16 | AWS infrastructure (Terraform) |
| P4 | 2 | Dec 17–18 | Server configuration (Ansible) and first deployment |
| P5 | 2 | Dec 19–20 | Continuous deployment, rollback, incident drill |
| P6 | 2 | Dec 21–22 | Backups, hardening, observability (stretch) |
| P7 | 2 | Dec 23–24 | Documentation, diagram, video, career assets |
| — | 1 | Dec 25 | **Submit** |

Rule: **do not start a phase until every acceptance criterion of the previous phase passes.** If you fall behind, drop STRETCH items first, then SHOULD items. Never drop a MUST.

---

### Phase 0 — Setup and foundations (Dec 3–4)

**Goal.** Accounts, tooling, repository skeleton and cost guardrails are in place, so that no later phase is blocked by admin work.

**Tasks**

1. Install and verify locally: Git, Docker Desktop, AWS CLI v2, Terraform, Ansible (WSL or Linux), Node.js, Python 3.12, `jq`.
2. Create a **public** GitHub repository named `paynudge`. Add `LICENSE` (MIT or Apache-2.0), `.gitignore`, `.editorconfig`, `README.md` stub, `CLAUDE.md`, and this file at `docs/PROJECT_SPEC.md`.
3. Protect `main`: require a pull request and passing checks. All work happens on short-lived branches.
4. AWS account hardening:
   - Root user: strong password, MFA enabled, **no access keys**. Use root only for billing.
   - Create an administrator identity for daily use (IAM Identity Center user preferred, otherwise an IAM user with MFA).
   - Choose **one region** and use it everywhere. Record it in `docs/versions.md`.
   - Enable S3 Block Public Access at the account level.
5. Cost guardrails, **before creating any resource**:
   - AWS Budgets: a monthly cost budget of **20 USD** with alerts at 50%, 80%, 100% actual and 100% forecast.
   - Cost Anomaly Detection with an email alert.
   - Decide the mandatory tag set: `project=paynudge`, `env=prod`, `owner=<you>`, `managed-by=terraform`.
6. Install pre-commit hooks: formatting, `gitleaks`, `terraform fmt`, end-of-file and trailing-whitespace fixers.
7. Create `docs/AI-USAGE.md` and start logging from today. The course grades this.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P0-AC-01 | `docker version`, `aws --version`, `terraform version`, `ansible --version` all succeed. |
| P0-AC-02 | The repository exists, `main` is protected, and the first commit is pushed. |
| P0-AC-03 | Root MFA is enabled and the root user has no access keys (screenshot saved). |
| P0-AC-04 | A 20 USD budget alert is active (screenshot saved). |
| P0-AC-05 | `pre-commit run --all-files` passes. |
| P0-AC-06 | `docs/AI-USAGE.md` has its first entry. |

**Evidence to capture:** `docs/evidence/p0/` — tool version output, budget screenshot, IAM screenshot.

---

### Phase 1 — Application and containers (Dec 5–9)

**Goal.** A working PayNudge MVP that a stranger can start with one command.

**Tasks**

1. **API** (`apps/api`): FastAPI application implementing FR-01 to FR-07, FR-12 to FR-15. SQLAlchemy models matching Section 3.5, Alembic migrations, a `seed` command that creates a demo user with sample data.
2. **Worker and scheduler** (`apps/worker`): one image, two commands — `scheduler` (loop every 15 minutes, enqueue due reminders) and `worker` (consume the queue, send, mark sent). Implement the idempotency logic of Section 3.7 exactly.
3. **Web** (`apps/web`): Next.js pages for login, clients list and form, invoice list and form, invoice detail with Send / Mark paid / Pause, dashboard, and the public invoice page.
4. **Email adapter**: an interface with two implementations, SMTP and SES, selected by the `EMAIL_BACKEND` environment variable.
5. **Logging**: JSON to stdout with `timestamp`, `level`, `service`, `request_id`. Never log passwords, tokens or full email bodies.
6. **Dockerfiles**: multi-stage; base images pinned by digest; a non-root user; no build tools in the final stage; a `.dockerignore` for each service.
7. **Compose** (`deploy/local/docker-compose.yml`): `postgres`, `redis`, `mailpit`, `migrations` (runs once), `api`, `worker`, `scheduler`, `web`. Health checks and `depends_on: condition: service_healthy`.
8. **Tests** (`apps/api/tests`): unit tests for the status machine (FR-05), reminder scheduling (FR-07), tenant scoping (FR-02) and idempotency (FR-09). One end-to-end script that registers a user, creates an overdue invoice, runs the scheduler and asserts that exactly one email arrives in Mailpit.
9. **Makefile**: `up`, `down`, `logs`, `test`, `lint`, `seed`, `e2e`.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P1-AC-01 | `make up` on a clean clone brings the whole stack up; the README steps are sufficient. |
| P1-AC-02 | Creating an invoice with a past due date and running the scheduler produces exactly **one** email in Mailpit. |
| P1-AC-03 | Pushing the same reminder id onto the queue twice still results in exactly one email (automated test). |
| P1-AC-04 | `docker inspect` shows every application container running as a non-root user. |
| P1-AC-05 | Every image is under 300 MB; actual sizes are recorded in `docs/evidence/p1/image-sizes.txt`. |
| P1-AC-06 | `make test` passes with at least 70% line coverage on `apps/api`. |
| P1-AC-07 | Logging in as user A and requesting user B's invoice by id returns 404 (test). |
| P1-AC-08 | `gitleaks detect` reports no findings. |

**Evidence to capture:** screenshots of the dashboard, the public invoice page and the Mailpit inbox; `docker images` output; test report.

---

### Phase 2 — CI and DevSecOps (Dec 10–14)

**Goal.** Every change is automatically tested and scanned. Vulnerable or secret-carrying code cannot be merged.

**Tasks**

1. `.github/workflows/pr.yml`, triggered on pull requests:
   - `ruff` and `eslint`
   - `pytest` with coverage
   - **Gitleaks** on the diff and full history
   - **Hadolint** on every Dockerfile
   - **Trivy** `fs` (dependencies) and `config` (Dockerfiles, Compose)
   - `docker build` for all three images (build only, no push)
2. `.github/workflows/release.yml`, triggered on push to `main`:
   - Build with BuildKit and GitHub Actions layer cache; tag each image with the **full git SHA**
   - **Trivy image** scan — fail on `CRITICAL` **that has a fix available**; report `HIGH` without failing
   - **Syft** SBOM in SPDX JSON, uploaded as an artifact; **Grype** scan of the SBOM
   - Push to **GHCR** for now; the switch to ECR happens in Phase 3
3. Workflow hardening: top-level `permissions: contents: read`, elevated per job only; all third-party actions pinned by commit SHA; `concurrency` set to cancel superseded runs.
4. Enable Dependabot or Renovate for Python, npm, Docker and GitHub Actions.
5. Add the status badge to the README.
6. **Incident drill INC-001.** Deliberately pin an old base image with a known critical vulnerability. Watch the pipeline fail. Patch it. Watch it pass. Write `docs/incidents/INC-001-vulnerable-base-image.md` using the template in Section 12.2. Capture both screenshots.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P2-AC-01 | A pull request containing a fake AWS key is blocked by Gitleaks. |
| P2-AC-02 | A pull request with a vulnerable base image is blocked by Trivy; the patched version passes. |
| P2-AC-03 | Every release run uploads three SBOM artifacts, one per image. |
| P2-AC-04 | Every third-party action is pinned to a commit SHA, and no workflow grants write-all permissions. |
| P2-AC-05 | Images are tagged with the git SHA; no `latest` tag is pushed. |
| P2-AC-06 | Median pull-request pipeline duration is measured and recorded (target under 10 minutes). |
| P2-AC-07 | `docs/incidents/INC-001-...md` is complete, with red and green screenshots. |

**Evidence to capture:** red run, green run, Gitleaks failure, SBOM artifact, duration table.

---

### Phase 3 — AWS infrastructure with Terraform (Dec 15–16)

**Goal.** The whole environment exists as reviewed code and can be created or destroyed with one command.

**Tasks**

1. `infra/terraform/bootstrap` (run once, local state, then commit the state file **only if it contains no secrets** — otherwise keep it local and document that):
   - S3 bucket for Terraform state: versioning on, SSE encryption, public access blocked.
   - GitHub OIDC identity provider.
   - IAM role `paynudge-github-actions` whose trust policy restricts it to **your repository and the `main` branch**, with permissions for ECR push and `ssm:SendCommand` on your instance only.
2. `infra/terraform/envs/prod`, using the S3 backend with `use_lockfile = true`:
   - VPC with one public subnet, internet gateway, route table. **No NAT Gateway.**
   - Security group: inbound 80 and 443 from anywhere; inbound 22 **from your IP only**; all outbound.
   - EC2 `t3.small` (Amazon Linux 2023 or Ubuntu LTS), 30 GB gp3 encrypted root volume, IMDSv2 required.
   - Instance profile with: SSM managed instance core, ECR read-only, `ssm:GetParameter` on `/paynudge/*`, S3 write on the backup bucket.
   - Elastic IP associated with the instance.
   - Three ECR repositories (`paynudge/api`, `paynudge/web`, `paynudge/worker`): immutable tags, scan on push, lifecycle policy keeping the last 20 images.
   - S3 bucket for database backups, versioned, encrypted, lifecycle expiry after 30 days.
   - SES: verify your sender identity and your own test recipient addresses.
   - `default_tags` on the AWS provider with the tag set from Phase 0.
3. Put the application secrets into **SSM Parameter Store** as `SecureString` under `/paynudge/prod/*`: `DATABASE_URL`, `JWT_SECRET`, `SES_SMTP_USER`, `SES_SMTP_PASSWORD`. Create them with the CLI, never in Terraform code.
4. `.github/workflows/terraform.yml`: on pull requests run `fmt`, `validate`, `tflint`, Trivy config and `plan`, posting the plan as a comment. `apply` only by manual dispatch.
5. Generate module documentation with `terraform-docs`.
6. Switch the release workflow from GHCR to **ECR** using the OIDC role.
7. `make env-up` and `make env-down` wrappers around Terraform.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P3-AC-01 | No AWS access keys exist in GitHub secrets; CI assumes a role through OIDC (trust policy shown in evidence). |
| P3-AC-02 | `terraform apply` creates the environment; `terraform destroy` removes it; the Tag Editor shows no leftover `project=paynudge` resources apart from bootstrap. |
| P3-AC-03 | State is stored in S3, encrypted and versioned, and a second concurrent plan is blocked by the lock. |
| P3-AC-04 | Trivy config reports no HIGH or CRITICAL misconfigurations, or each exception is justified in a comment. |
| P3-AC-05 | Port 22 is reachable only from your IP; this is visible in the security group rules. |
| P3-AC-06 | Images are pushed to ECR with immutable, SHA-based tags. |
| P3-AC-07 | A Terraform pull request shows the plan as a comment. |

**Evidence to capture:** plan comment, `terraform destroy` output, ECR screenshot, security group screenshot.

---

### Phase 4 — Server configuration and first deployment (Dec 17–18)

**Goal.** The EC2 instance is configured by code, and PayNudge is live on HTTPS.

**Tasks**

1. `infra/ansible/` with `inventory.yml` (the Elastic IP) and `playbook.yml`:
   - Install Docker Engine and the Compose plugin from the official repository, pinned.
   - Create the `paynudge` system user and `/opt/paynudge`.
   - Install the AWS CLI and the SSM agent (usually preinstalled on Amazon Linux).
   - Configure `logrotate` for Docker JSON logs and set `max-size` and `max-file` in `/etc/docker/daemon.json`.
   - Enable automatic security updates.
   - Harden SSH: disable password authentication and root login.
   - Install a `systemd` unit `paynudge.service` that runs `docker compose up -d` from `/opt/paynudge` on boot.
   - Install `/opt/paynudge/deploy.sh`: fetch parameters from SSM into `.env` with mode `0600`, `aws ecr get-login-password | docker login`, pull the tagged images, run the migrations container, then `docker compose up -d`.
   - Install `/opt/paynudge/backup.sh` and a nightly `systemd` timer: `pg_dump` compressed, upload to the S3 backup bucket with a dated key.
2. `deploy/prod/docker-compose.yml`: the same services as local, minus Mailpit, plus **Caddy**. Images come from ECR by SHA tag, injected as `IMAGE_TAG`. Postgres uses a named volume. Nothing but Caddy publishes a host port.
3. `deploy/prod/Caddyfile`: hostname `paynudge-<ip-with-dashes>.sslip.io`, automatic HTTPS, reverse proxy `/api/*` to `api:8000` and everything else to `web:3000`. Add security headers (HSTS, `X-Content-Type-Options`, `Referrer-Policy`). Do **not** expose `/metrics` publicly.
4. Run the playbook, then run `deploy.sh` manually once with a known image tag.
5. Verify in a browser and run the end-to-end flow against production with SES: create an invoice with a past due date, wait for the scheduler, confirm the email arrives.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P4-AC-01 | The playbook is idempotent: a second run reports zero changes. |
| P4-AC-02 | The site is reachable over HTTPS with a valid certificate (padlock screenshot). |
| P4-AC-03 | A real reminder email is delivered through SES to a verified address (screenshot). |
| P4-AC-04 | Rebooting the instance brings the stack back automatically through the systemd unit. |
| P4-AC-05 | `.env` on the server is mode `0600`, owned by the app user, and contains no value that exists in Git. |
| P4-AC-06 | Only Caddy publishes host ports; `docker ps` shows no other published port. |

**Evidence to capture:** padlock screenshot, Ansible idempotency run, SES email screenshot, `docker ps` output.

---

### Phase 5 — Continuous deployment, rollback and incident drill (Dec 19–20)

**Goal.** Merging to `main` deploys automatically, and a bad release can be reversed in minutes.

**Tasks**

1. Extend `release.yml` with a `deploy` job that runs only after the scan jobs succeed:
   - Assume the OIDC role.
   - `aws ssm send-command` targeting the instance by tag, running `/opt/paynudge/deploy.sh <git-sha>`.
   - Poll the command until it completes; fail the job if the command fails.
   - Smoke test: `curl -fsS https://<host>/healthz` and one authenticated API call.
2. Protect the deploy job with a GitHub **environment** named `prod` so that the deployment is recorded and can require approval.
3. Implement rollback: `deploy.sh <previous-sha>`, plus a manual `workflow_dispatch` input to deploy any tag. Document it in `docs/runbooks/rollback.md`.
4. Keep the previous release's tag in a file on the server so rollback needs no lookup.
5. **Incident drill INC-002.** Deploy a deliberately broken release (for example, the API fails to start because of a bad environment variable). Observe the failed smoke test, roll back, and record the time to recovery. Write `docs/incidents/INC-002-failed-release-rollback.md`.
6. Record the lead time from merge to live for NFR-04.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P5-AC-01 | Merging a visible change to `main` appears on the live site with no manual SSH or `scp`. |
| P5-AC-02 | A failing health check causes the pipeline job to fail, and the failure is visible in the run log. |
| P5-AC-03 | Rollback to the previous SHA completes in under 5 minutes and is documented in a runbook. |
| P5-AC-04 | Lead time from merge to live is measured and recorded (target under 15 minutes). |
| P5-AC-05 | `docs/incidents/INC-002-...md` is complete, with a timeline and a recovery time. |
| P5-AC-06 | The GitHub `prod` environment shows the deployment history. |

**Evidence to capture:** a screen recording of commit to live, the failed deployment, the rollback, timing notes.

---

### Phase 6 — Backups, hardening and observability (Dec 21–22)

**Goal.** Prove the data can be restored and, if time allows, that the system can be observed.

**Tasks (MUST)**

1. Verify the nightly backup timer; confirm the object exists in S3.
2. **Restore drill**: start a throwaway Postgres container, restore the dump, and verify row counts match. Time it. Record RTO and RPO in `docs/runbooks/restore.md` for NFR-08.
3. Security review pass:
   - Confirm IMDSv2 is enforced.
   - Confirm no container runs as root, and add `read_only: true` plus `cap_drop: [ALL]` where the service allows it.
   - Confirm the security group has no `0.0.0.0/0` on port 22.
   - Add basic rate limiting to the auth endpoints.
   - Run `trivy image` against the **running** production tags and record the result.
4. Write `docs/runbooks/` for: deploy, rollback, restore, "site is down", "emails are not being sent", rotate a secret.

**Tasks (STRETCH — only if P0 to P5 are fully green)**

5. Add an `observability` Compose profile: OpenTelemetry Collector, Prometheus, Grafana, Loki. Instrument the API with the OpenTelemetry SDK (FastAPI and SQLAlchemy auto-instrumentation). Expose business metrics: `invoices_created_total`, `reminders_sent_total`, `reminders_failed_total`.
6. Two Grafana dashboards (service golden signals; business overview) stored as JSON in `observability/dashboards/`.
7. Two alerts: API error rate above 5% for 5 minutes, and any reminder still `pending` more than 30 minutes past `scheduled_for`.
8. Note: the observability stack needs roughly 1.5 GB of memory. On a `t3.small` (2 GB) it may not fit alongside the application. Either resize to `t3.medium` for the demo or run the stack locally and say so in the README.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P6-AC-01 | A backup object exists in S3 with a dated key. |
| P6-AC-02 | A restore has been performed and timed; RTO and RPO are recorded. |
| P6-AC-03 | The security review checklist is complete, with the Trivy result for the running images. |
| P6-AC-04 | At least five runbooks exist in `docs/runbooks/`. |
| P6-AC-05 | *(stretch)* A Grafana dashboard shows live traffic, and one alert has been made to fire deliberately. |

---

### Phase 7 — Documentation, demo and career assets (Dec 23–24)

**Goal.** Turn the work into something that can be graded and shown to employers.

**Tasks**

1. **README** following Section 13.1. Every number in the results table must be one you measured, with evidence linked.
2. **Architecture diagram**: export the Mermaid diagrams of Section 4 to PNG or SVG into `docs/architecture/`, keeping the source files.
3. Complete at least **six ADRs** in `docs/adr/`: EC2 over EKS, GitHub Actions over Azure DevOps, Redis over SQS, Postgres container over RDS, SSM over SSH, Caddy over nginx.
4. Record the **3–5 minute demo video** using the script in Section 13.3. Upload unlisted to YouTube or Loom and link it from the README.
5. Finalise `docs/AI-USAGE.md`: which tools, which tasks, which suggestions you rejected and why. The syllabus grades this, and "what did you reject" is the answer that impresses.
6. Update the **resume** with quantified bullets and the **LinkedIn** profile with the project in the Featured section.
7. Final pass: no secrets in history, README renders correctly, repository pinned on your GitHub profile.
8. Prepare the viva: rehearse the answers in Section 14 out loud.

**Acceptance criteria**

| ID | Criterion |
|---|---|
| P7-AC-01 | Someone else can run the project locally from the README alone. Test this with a classmate. |
| P7-AC-02 | The README results table contains only measured numbers, each linked to `docs/evidence/`. |
| P7-AC-03 | The video is between 3 and 5 minutes and covers the whole flow. |
| P7-AC-04 | Six or more ADRs, two incident reports and five or more runbooks are present. |
| P7-AC-05 | Resume and LinkedIn are updated; the repository is pinned. |
| P7-AC-06 | The submission checklist in Section 15 is complete. |

---

## 7. Repository layout

```
paynudge/
├── apps/
│   ├── api/                 FastAPI: src/, tests/, alembic/, Dockerfile, pyproject.toml
│   ├── worker/              worker + scheduler commands (shares the api package), Dockerfile
│   └── web/                 Next.js app, Dockerfile
├── deploy/
│   ├── local/               docker-compose.yml, .env.example
│   └── prod/                docker-compose.yml, Caddyfile, .env.example
├── infra/
│   ├── terraform/
│   │   ├── bootstrap/       state bucket, OIDC provider, CI role (run once)
│   │   └── envs/prod/       vpc, ec2, ecr, s3, ses, iam; backend.tf
│   └── ansible/             inventory.yml, playbook.yml, roles/, files/deploy.sh, files/backup.sh
├── observability/           (stretch) otel-collector/, prometheus/, dashboards/, alerts/
├── k8s-demo/                (stretch) kind config, Helm chart, Argo CD app, Kyverno policy
├── tests/load/              k6 scripts
├── docs/
│   ├── PROJECT_SPEC.md      this file
│   ├── architecture/        diagram sources and exports
│   ├── adr/                 0001-...md
│   ├── runbooks/            deploy, rollback, restore, site-down, email-failure, rotate-secret
│   ├── incidents/           INC-001-..., INC-002-...
│   ├── evidence/            p0/ p1/ ... p7/ — screenshots and command output
│   ├── AI-USAGE.md
│   └── versions.md
├── .github/workflows/       pr.yml, release.yml, terraform.yml
├── .pre-commit-config.yaml
├── Makefile
├── CLAUDE.md
├── LICENSE
└── README.md
```

---

## 8. Engineering conventions

| Area | Convention |
|---|---|
| Branching | Trunk-based. Short-lived branches, pull request into `main`, `main` always deployable. |
| Commits | Conventional Commits: `feat:`, `fix:`, `ci:`, `infra:`, `docs:`, `test:`, `chore:`. One concern per commit. |
| Image tags | Full git SHA. Never `latest`. ECR tags are immutable. |
| Naming | AWS resources: `paynudge-prod-<component>`, for example `paynudge-prod-app`. |
| Configuration | Twelve-factor. All configuration from environment variables; production secrets only from SSM Parameter Store. |
| Logging | JSON to stdout. Never log secrets, tokens or personal data. |
| Versions | Everything pinned, recorded in `docs/versions.md`. |
| Evidence | Save proof as you go into `docs/evidence/pN/`. Do not try to recreate it on 24 December. |
| AI usage | Log every significant AI-assisted task in `docs/AI-USAGE.md` on the same day. |

---

## 9. CI/CD specification

### 9.1 Pull-request workflow (`pr.yml`)

| Job | Tool | Failure policy |
|---|---|---|
| `lint` | ruff, eslint | Fail on any error |
| `test` | pytest with coverage | Fail if tests fail or coverage drops below 70% |
| `secrets` | Gitleaks | Fail on any finding |
| `dockerfile` | Hadolint | Fail on error level |
| `deps` | Trivy `fs` | Fail on CRITICAL with a fix available |
| `iac` | Trivy `config`, tflint | Fail on HIGH or CRITICAL |
| `build` | docker buildx (no push) | Fail on build error |

### 9.2 Release workflow (`release.yml`, push to `main`)

| Stage | Detail |
|---|---|
| Build | buildx with registry cache; tag `${{ github.sha }}` |
| Scan | Trivy image: **fail on CRITICAL with a fix**, report HIGH |
| SBOM | Syft SPDX JSON per image, uploaded as an artifact; Grype scan of the SBOM |
| Push | ECR, via OIDC role, immutable tags |
| Deploy | `aws ssm send-command` → `/opt/paynudge/deploy.sh <sha>`; wait for completion |
| Verify | `curl -fsS https://<host>/healthz`, plus one authenticated API call |
| Record | Append the deployed SHA to `docs/evidence/p5/deployments.md` (optional automation) |

### 9.3 Required GitHub configuration

| Setting | Value |
|---|---|
| Branch protection on `main` | Pull request required, all PR checks required, linear history, no force push |
| Environment `prod` | Used by the deploy job; deployment history recorded |
| Secrets | **No AWS keys.** Only non-AWS values if genuinely needed. |
| Variables | `AWS_REGION`, `AWS_ROLE_ARN`, `ECR_REGISTRY`, `APP_HOST`, `INSTANCE_TAG` |
| Permissions | Default `contents: read`; `id-token: write` only on jobs that assume the AWS role |

---

## 10. Security controls

| ID | Control | Phase |
|---|---|---|
| SEC-01 | Secret scanning in pre-commit and in CI (Gitleaks) | P0, P2 |
| SEC-02 | Dependency, image and IaC scanning with a severity gate (Trivy, Grype) | P2, P3 |
| SEC-03 | SBOM generated for every image and retained as an artifact (Syft) | P2 |
| SEC-04 | Third-party GitHub Actions pinned by commit SHA; least-privilege workflow permissions | P2 |
| SEC-05 | No long-lived AWS credentials: GitHub OIDC for CI, instance profile for the server | P3 |
| SEC-06 | Runtime secrets only in SSM Parameter Store as SecureString; `.env` is mode `0600` and never in Git | P3, P4 |
| SEC-07 | Root MFA, no root keys, S3 public access blocked, one administrative identity | P0 |
| SEC-08 | Security group: 22 restricted to your IP; no database or Redis port exposed to the internet | P3 |
| SEC-09 | Encryption at rest (EBS, S3, SSM SecureString) and TLS in transit (Caddy, Let's Encrypt) | P3, P4 |
| SEC-10 | IMDSv2 required on the instance | P3 |
| SEC-11 | Containers run as non-root; `cap_drop: [ALL]`; read-only root filesystem where possible | P1, P6 |
| SEC-12 | Immutable, SHA-tagged images; ECR scan on push | P3 |
| SEC-13 | Application: hashed passwords, tenant scoping, rate-limited auth, 128-bit public tokens | P1 |
| SEC-14 | No secrets or personal data in logs | P1 |
| SEC-15 | Automatic security updates on the host; SSH password authentication disabled | P4 |

---

## 11. Cost control

### 11.1 Estimated monthly and project cost

All figures are *estimates* for a low-cost region and must be verified with the AWS Pricing Calculator before Phase 3.

| Resource | Rate *(estimate)* | If left running 24/7 | For this project *(about 20 days, instance stopped overnight)* |
|---|---|---|---|
| EC2 `t3.small` | ~$0.021 / hour | ~$15 / month | ~$4 |
| EBS 30 GB gp3 | ~$0.08 / GB-month | ~$2.4 / month | ~$1.6 |
| Public IPv4 address | ~$0.005 / hour | ~$3.6 / month | ~$2.4 (charged even when stopped) |
| ECR storage | ~$0.10 / GB-month | ~$0.5 | ~$0.5 |
| S3 (state and backups) | usage-based | under $0.5 | under $0.5 |
| SES, SSM, data transfer | usage-based | under $1 | under $1 |
| **Total** | | **~$23 / month** | **~$10** |

New AWS accounts receive credits that typically cover this entirely. Check your Billing console for your credit balance and expiry.

### 11.2 Rules

- **Stop the instance** when you finish for the day: `aws ec2 stop-instances --instance-ids <id>`. Start it again with `start-instances`. The Elastic IP is retained.
- Keep the **20 USD budget alert** active from day one.
- Never create a NAT Gateway, a load balancer or an EKS cluster in this project.
- Run `terraform destroy` **only after the project is graded**. Before that, stopping the instance is enough.
- Check Cost Explorer every few days. Costs appear with roughly a one-day lag.

---

## 12. Templates

### 12.1 ADR

```markdown
# NNNN. <short title>

- Status: Accepted
- Date: YYYY-MM-DD

## Context
What problem are we solving, and under what constraints (time, budget, syllabus scope)?

## Options considered
1. <option> — pros, cons
2. <option> — pros, cons

## Decision
What we chose.

## Consequences
Positive, negative, and what we would do differently with more time or budget.
```

### 12.2 Incident report (RCA)

```markdown
# INC-00X: <title>

## Summary
One paragraph describing the impact in user terms.

## Timeline (UTC)
- HH:MM  Change introduced
- HH:MM  Detected by <alert / pipeline / manual check>
- HH:MM  Mitigation started
- HH:MM  Service restored

## Detection
What told us, and how long it took.

## Root cause
The technical cause, and why the existing safeguards did not prevent it. Use five whys.

## Resolution
What actually fixed it.

## Time to recovery
X minutes.

## Action items
| Action | Owner | Status |
|---|---|---|

## Lessons learned
What went well, what to improve.
```

### 12.3 AI usage log entry

```markdown
## YYYY-MM-DD — <task>
- Tool: Claude Code / Copilot CLI / Claude chat
- Prompt intent: <what I asked for>
- What I accepted: <...>
- What I rejected and why: <...>
- What I verified myself: <tests run, docs checked>
```

---

## 13. Presentation

### 13.1 README structure

1. Title, one-line description, CI badge, live URL, demo video link.
2. The problem and who it is for (three sentences).
3. Architecture diagram.
4. **Results table** — measured numbers only, each linked to evidence:

   | Metric | Value |
   |---|---|
   | Pull-request pipeline duration (median) | … |
   | Lead time, merge to live | … |
   | Rollback time | … |
   | Database restore time | … |
   | Image sizes (api / web / worker) | … |
   | AWS cost for the project | … |

5. Tech stack, and the Azure-to-AWS mapping table from Section 5.1.
6. How it works: commit to production in 8 steps.
7. Security: what is scanned, what blocks a release, where secrets live.
8. Run it locally (copy-paste commands).
9. Deploy it to AWS (copy-paste commands).
10. Repository map; links to ADRs, runbooks, incidents.
11. Cost and teardown.
12. What I learned, what I would do next (EKS, Argo CD, OpenTelemetry — the capstone).
13. Credits: AI-assisted development statement, third-party licences.

### 13.2 Honesty rules

- Never publish a number you did not measure.
- State plainly that the application code was AI-assisted and that your focus is the platform.
- Be ready to explain **every line** of the pipeline, Terraform and Ansible yourself. That is what the viva will test.

### 13.3 Demo video script (3–5 minutes)

| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | The live site: create an invoice, open the public link | The problem and the product |
| 0:30–1:10 | Architecture diagram | The pieces, and why EC2 rather than EKS for a 3-week project |
| 1:10–2:10 | A pull request: Gitleaks blocking a secret, Trivy blocking a vulnerable image, the SBOM artifact | Security is automated and shifted left |
| 2:10–3:00 | Merge to `main`: the pipeline builds, scans, pushes to ECR, deploys over SSM, smoke test passes; the change is live | No manual SSH, no stored credentials |
| 3:00–3:40 | Trigger a reminder: invoice overdue, scheduler runs, email arrives | The business feature working end to end |
| 3:40–4:20 | The rollback demo and INC-002 | Operability and incident handling |
| 4:20–5:00 | Terraform destroy/apply mention, cost table, repository links | Reproducibility and cost awareness |

### 13.4 What to submit

- Repository URL (public).
- Live URL.
- Video link.
- A one-page PDF cover note: what was built, the Azure-to-AWS substitution and why it was approved, and a mapping of each course requirement to where it is satisfied.
- Updated resume PDF and LinkedIn URL.

### 13.5 Resume bullets (adapt with your real numbers)

- Built and deployed a four-service invoicing platform on AWS with a fully automated CI/CD pipeline; lead time from merge to production under X minutes.
- Implemented DevSecOps gates (Gitleaks, Trivy, Syft/Grype SBOM) that block secrets and fixable critical vulnerabilities before release.
- Provisioned all infrastructure as code with Terraform and configured servers with Ansible; the environment is reproducible from zero with one command.
- Eliminated long-lived cloud credentials by using GitHub OIDC and EC2 instance profiles; deployments run over AWS Systems Manager with no SSH.
- Documented six architecture decisions, five runbooks and two incident post-mortems; demonstrated rollback in under five minutes.

---

## 14. Viva and interview preparation

Rehearse these aloud with a PayNudge example.

1. Walk me through what happens from `git push` to the change being live.
2. Why EC2 and Docker Compose instead of Kubernetes? What would you change for real traffic?
3. How does GitHub Actions get permission to touch your AWS account, and why is that safer than access keys?
4. Where do production secrets live, who can read them, and how would you rotate one?
5. What is an SBOM, and why does your pipeline produce one?
6. Your pipeline fails on CRITICAL but not HIGH. Defend that policy.
7. How do you guarantee a client never receives the same reminder twice?
8. The site is down. Walk me through your first five minutes.
9. How do you roll back, and how long does it take?
10. How much does this cost per month, and what are the three biggest line items?
11. How did you use AI, and what did you reject from it?
12. What is missing from this project that a production system would need?

---

## 15. Submission checklist

**Product**
- [ ] US-01 to US-07 all working on the live site
- [ ] Reminder idempotency proven by an automated test
- [ ] Test coverage of `apps/api` at 70% or above

**Platform**
- [ ] Multi-stage, non-root images; all under 300 MB
- [ ] `make up` works from a clean clone
- [ ] PR pipeline: lint, tests, Gitleaks, Hadolint, Trivy fs and config
- [ ] Release pipeline: build, Trivy image, Syft SBOM, Grype, push to ECR
- [ ] All AWS resources created by Terraform; remote state in S3 with locking
- [ ] Server configured by an idempotent Ansible playbook
- [ ] Automated deployment over SSM, with a smoke test and no SSH from CI
- [ ] No long-lived AWS keys anywhere
- [ ] HTTPS with a valid certificate
- [ ] Nightly backup to S3, and a timed restore drill
- [ ] Rollback demonstrated and documented

**Documentation**
- [ ] README with architecture diagram and a measured results table
- [ ] Six or more ADRs
- [ ] Five or more runbooks
- [ ] INC-001 and INC-002 post-mortems
- [ ] `docs/AI-USAGE.md` complete
- [ ] `docs/versions.md` complete
- [ ] `docs/evidence/` populated for every phase

**Career**
- [ ] 3–5 minute demo video, linked
- [ ] Resume updated with quantified bullets
- [ ] LinkedIn updated with the project featured
- [ ] Repository pinned on your GitHub profile

**Submission**
- [ ] Cover note PDF mapping each course requirement to its evidence
- [ ] Instance stopped, budget alert still active
- [ ] Submitted on or before 25 December

---

## 16. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Time runs out | High | Phases are ordered by value. Drop STRETCH first, then SHOULD. P1, P2, P4 and P5 are the graded core. |
| AWS bill grows unexpectedly | High | Budget alert from day one; stop the instance nightly; no NAT Gateway, no load balancer, no EKS. |
| Card or account problem on AWS | High | Resolve this during Phase 0, not Phase 3. If AWS is unavailable, fall back to a cheap VPS and document the substitution. |
| SES sandbox blocks email | Medium | Verify your own sender and recipient addresses; this is sufficient for a demo. Do not request production access. |
| The observability stack exhausts the instance memory | Medium | It is a STRETCH item. Run it locally, or resize to `t3.medium` only for the recording. |
| Cannot explain AI-generated code in the viva | High | Review every change the same day; write the README, ADRs and incident reports yourself; rehearse Section 14. |
| A tool changes or is deprecated mid-project | Medium | Pin versions; check release notes; record any substitution as an ADR. |
| Losing evidence and trying to recreate it at the end | Medium | Save screenshots into `docs/evidence/pN/` the moment something works. |

---

## 17. Daily routine

1. Open `docs/PROJECT_SPEC.md` at the current phase.
2. Tell the agent which phase and which acceptance criteria you are working on.
3. Work in small commits on a branch; open a pull request; let the pipeline run.
4. Save evidence for anything that now works.
5. Add one entry to `docs/AI-USAGE.md`.
6. **Stop the EC2 instance** if it is running.
7. Update the phase checklist in this file or in the README.
