# Pinned versions

Rule (spec Section 5): use the latest stable release when a tool is added, pin it exactly, record it here.
Raw output: [evidence/p0/tool-versions.txt](evidence/p0/tool-versions.txt).

## Cloud

| Setting | Value | Added |
|---|---|---|
| AWS region (only region used) | `ap-southeast-1` (Singapore) | 2026-12-03 |
| Mandatory tags | `project=paynudge`, `env=prod`, `owner=abdullah-sheikh`, `managed-by=terraform` (applied by `default_tags` in both Terraform root modules since 2026-12-11) | 2026-12-03 |
| EC2 image (Amazon Linux 2023) | release `2023.12.20261204`, kernel 6.18, x86_64, standard (not minimal): name pattern `al2023-ami-2023.12.20261204.*-kernel-6.18-x86_64`, owner `amazon` (only AWS's build suffix is a wildcard). Release found in the AL2023 release notes (newest on 2026-12-12; AMIs listed for kernels 6.18, 6.12 and 6.1); the owner confirms the AMI exists with a read-only `describe-images` before the first plan. The instance ignores later AMI changes; a new pin means a deliberate replace ([ADR 0019](adr/0019-prod-environment.md)) | 2026-12-12 |
| Instance type | `t3.small`, CPU credits `standard` (a local in `envs/prod/compute.tf`, not a variable) | 2026-12-12 |

## Server (installed by `infra/ansible`, [ADR 0023](adr/0023-ansible-server-setup-and-deploy-script.md))

| Item | Version | Pin | Added |
|---|---|---|---|
| Docker Engine | `docker-25.0.18-1.amzn2023.0.4` (Amazon Linux package) | the AL2023 release of the AMI (2023.12.20261204), to which AL2023 locks its repositories; version seen in `make ansible-test` on the container of that release, to be confirmed on the server (`rpm -q docker`). **Since 2026-12-21 security updates may move it** (see the `releasever` row) | 2026-12-17 |
| dnf release (`/etc/dnf/vars/releasever`) | `latest` | deliberately **not** pinned: the AMI's locked release gets no later fixes (0 security updates locked, 5 with `latest`, checked 2026-12-21), so dnf-automatic follows the newest Amazon Linux release. Every package on the server can now change through a security advisory; `rpm -q <name>` on the server shows what runs ([ADR 0024](adr/0024-server-hardening-and-database-backups.md)) | 2026-12-21 |
| dnf-automatic | `dnf-automatic-4.14.0-1.amzn2023.0.9` (Amazon Linux package; security updates only, applied daily by `dnf-automatic.timer`, no reboot) | installed from the AMI's release, then updated like any package | 2026-12-21 |
| dnf-plugins-core | `dnf-plugins-core-4.3.0-13.amzn2023.0.7` (for `dnf needs-restarting -r`) | as dnf-automatic | 2026-12-21 |
| OpenSSH server | `openssh-server-9.9p1-16.amzn2023.0.1` (preinstalled on the AMI; settings in `sshd_config.d/00-paynudge.conf`) | as dnf-automatic | 2026-12-21 |
| AWS CLI (used by `deploy.sh` and `backup.sh`) | `awscli-2-2.38.0-1.amzn2023.0.1` in the AMI's release (the `--if-none-match` and `--checksum-algorithm` options of `s3api put-object` exist in it) | preinstalled on the AMI; as dnf-automatic | 2026-12-21 |
| Caddy's user | UID and GID `10002` in `deploy/prod/docker-compose.yml` (no other container uses it) | fixed number, not a version | 2026-12-21 |
| Docker Compose plugin | 2.40.3 (the version of the WSL toolchain that ran the local test of `deploy/prod`; newest release on 2026-12-17: 5.8.1) | binary `docker-compose-linux-x86_64`, SHA-256 `dba9d98e1ba5bfe11d88c99b9bd32fc4a0624a30fafe68eea34d61a3e42fd372` from the release's `checksums.txt`, checked by `get_url` (`infra/ansible/group_vars/all.yml`) | 2026-12-17 |

### Prices used for the cost estimate (not verified)

Used in [ADR 0019](adr/0019-prod-environment.md) and the Phase 3 PR 2 plan, for `ap-southeast-1`
on 2026-12-12. **The t3.small and gp3 prices are unverified**: the t3.small rate comes from a
third-party price list (DoiT), and the gp3 rate is from memory, because no AWS page in the search
showed the Singapore figure. **Both must be checked in the AWS Pricing Calculator**
(<https://calculator.aws/>, region Asia Pacific (Singapore)) before the first `terraform apply`,
and this table corrected if they differ.

| Item | Price used | Status |
|---|---|---|
| EC2 `t3.small` Linux on-demand | 0.0264 USD/hour (about 19.27 USD per 730 hours) | **unverified**: check in the Pricing Calculator |
| EBS gp3 storage | 0.096 USD/GB-month (30 GB: about 2.88 USD) | **unverified**: check in the Pricing Calculator |
| Public IPv4 address (the Elastic IP, also while stopped) | 0.005 USD/hour (about 3.65 USD a month) | same price in every region (AWS, since 2024-02-01) |
| ECR storage | 0.10 USD/GB-month | from the spec (Section 11.1) |

## Terraform (`infra/terraform`)

Each root module commits its `.terraform.lock.hcl`, which fixes the exact provider version and
its checksums; `make tf-validate` initialises with `-lockfile=readonly`, so it fails instead of
changing a lock file ([ADR 0018](adr/0018-terraform-state-and-bootstrap.md)).

| Item | Constraint in code | Locked / used | Where | Added |
|---|---|---|---|---|
| Terraform CLI | `required_version = ">= 1.17"` | 1.17.1 in WSL (see the toolchain table) | `bootstrap/versions.tf`, `envs/prod/versions.tf` | 2026-12-11 |
| `hashicorp/aws` provider | `~> 6.75.0` (patch updates only) | 6.75.0 (newest release on 2026-12-11) | both root modules, `.terraform.lock.hcl` | 2026-12-11 |
| S3 backend locking | `use_lockfile = true` (no DynamoDB table) | built into Terraform since 1.10 | `envs/prod/versions.tf` | 2026-12-11 |

Phase 3 PR 2 (2026-12-12) adds resources to `envs/prod` with the same provider version; no new
provider or module, so both lock files are unchanged.

## Local toolchain (WSL 2, Ubuntu 24.04.5 LTS)

| Tool | Version | Source | Added |
|---|---|---|---|
| Docker Engine (client and server) | 29.1.3 | Ubuntu `docker.io` package | 2026-12-03 |
| Docker Compose plugin | 2.40.3 | Ubuntu `docker-compose-v2` package | 2026-12-03 |
| AWS CLI | 2.36.6 | AWS installer | 2026-12-03 |
| Terraform | 1.17.1 | HashiCorp apt repo (1.17.3 is available; upgrade before Phase 3) | 2026-12-03 |
| TFLint | 0.66.0 (bundled `terraform` ruleset 0.17.0, default rules, no config file) | already in `/usr/local/bin` in WSL; install source not recorded. Run by hand on both root modules in Phase 3 PR 2; it moves into CI, pinned, with `terraform.yml` (spec task 4) | 2026-12-12 |
| Ansible (core) | 2.16.3 | Ubuntu apt (`/usr/bin`; still installed, but no longer first on `PATH`, see the next row) | 2026-12-03 |
| Ansible (control node used since Phase 4) | package `ansible` 14.7.0 with `ansible-core` 2.21.7 | `pipx install ansible==14.7.0` (installed 2026-12-09; reached through links in `/usr/local/bin`). Runs `make ansible-apply`; the playbook uses `ansible.builtin` only. Its bundled `community.docker` collection is used only by `make ansible-test` ([ADR 0023](adr/0023-ansible-server-setup-and-deploy-script.md)) | 2026-12-17 |
| ansible-lint | 26.11.1 | pipx (installed 2026-12-09). Run by hand on `infra/ansible` in Phase 4 PR 4 (profile `production`, 0 findings); not part of `make` or CI | 2026-12-17 |
| Git | 2.43.0 | Ubuntu apt | 2026-12-03 |
| Python | 3.12.3 | Ubuntu apt | 2026-12-03 |
| Node.js (LTS "Lithium") | 26.14.0 | nodejs.org tarball, SHA-256 verified, in `~/.local/opt` | 2026-12-03 |
| npm | 11.21.3 | bundled with Node.js | 2026-12-03 |
| jq | 1.7 | Ubuntu apt | 2026-12-03 |
| GNU Make | 4.3 | Ubuntu apt | 2026-12-03 |
| pipx | 1.4.3 | Ubuntu apt | 2026-12-03 |
| pre-commit | 4.7.0 | `pipx install pre-commit==4.7.0` | 2026-12-03 |
| Gitleaks (standalone CLI) | 8.30.1 | GitHub release tarball, SHA-256 verified, in `~/.local/bin` | 2026-12-03 |
| uv | 0.13.12 | `pipx install uv==0.13.12` (enforced by `required-version` in `apps/api/pyproject.toml`) | 2026-12-03 |
| curl | 8.5.0 | Ubuntu apt (used by `docs/evidence/p2/pr4-ghcr-tags.sh`, anonymous read of the GHCR tag lists) | 2026-12-10 |
| PyYAML | 6.0.1 | Ubuntu apt `python3-yaml` (used by `docs/evidence/p2/pr5-dependabot-checks.sh`) | 2026-12-10 |

## Container base images

Pinned by digest of the multi-platform image index. Update the tag and the digest together.

| Image | Tag | Digest | Used by | Added |
|---|---|---|---|---|
| `python` | `3.12.16-slim-trixie` | `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` | `apps/api/Dockerfile` (build, test, runtime); `apps/worker/Dockerfile` (build, runtime) since 2026-12-04 | 2026-12-03 |
| `ghcr.io/astral-sh/uv` | `0.13.12` | `sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb` | `apps/api/Dockerfile` and `apps/worker/Dockerfile` (build stage only) | 2026-12-03 |
| `postgres` | `19.0-alpine3.24` | `sha256:cac45fb483caee3668946088a1c0532db89d5285c28dbfeac889b4068296e06f` | `deploy/local/docker-compose.yml`; `deploy/prod/docker-compose.yml` since 2026-12-17 | 2026-12-03 |
| `redis` | `8.12.0-alpine3.23` | `sha256:5af80107c1eeecb484a2269b80a26d12bfa6521787da4663bd9f19f60a163483` | `deploy/local/docker-compose.yml`; `deploy/prod/docker-compose.yml` since 2026-12-17 | 2026-12-03 |
| `caddy` | `2.11.9-alpine` (Caddy v2.11.9, latest release, 2026-11-05; the Alpine variant has `wget` for the health check) | `sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0` | `deploy/prod/docker-compose.yml` ([ADR 0022](adr/0022-production-compose-stack-and-caddy.md)) | 2026-12-17 |
| `node` | `26.14.0-trixie-slim` | `sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389` | `apps/web/Dockerfile` (deps, check, build; the runtime stage is this image with npm and the C headers removed, copied into `scratch`) | 2026-12-04 |
| `axllent/mailpit` | `v1.34.1` | `sha256:1c0beb8db617aa61841cfcbb166529a6c246f606059038e3b0bf08d609fbfb3d` | `deploy/local/docker-compose.yml`; `deploy/prod/compose.local-test.yml` since 2026-12-17 (local test of the production stack; never on the server) | 2026-12-04 |

Not a pinned version: the incident drill INC-001 (Phase 2 PR 6b, #17) set the worker to
`python:3.12.11-slim-trixie@sha256:47ae396f09c1303b8653019811a8498470603d7ffefc29cb07c88f1f8cb3d19f`
in one commit (`d03a051`) on the drill branch only, so that the image gate would fail. The next
commit moved it back to `3.12.16-slim-trixie` (above). It was never on `main` and never released
([INC-001](incidents/INC-001-vulnerable-base-image.md)).

## CI (GitHub Actions)

Every action is pinned to a full commit SHA; `make check-pins` fails otherwise
([ADR 0014](adr/0014-ci-reuses-the-makefile-and-pinned-tools.md)). Update the SHA and the tag
comment together.

| Item | Version | Pin | Used by | Added |
|---|---|---|---|---|
| Runner image | `ubuntu-24.04` | GitHub-hosted label (not `ubuntu-latest`) | `.github/workflows/pr.yml`; `release.yml` since 2026-12-09; `deploy.yml` since 2026-12-22 | 2026-12-07 |
| `actions/checkout` | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` | `.github/workflows/pr.yml`; `release.yml` (jobs `scan` and `push`) since 2026-12-09; `deploy.yml` since 2026-12-22 | 2026-12-07 |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | `pr.yml` (scan reports); `release.yml` (SBOMs, reports, image tars) since 2026-12-09 | 2026-12-09 |
| `actions/cache` | v6.1.0 | `55cc8345863c7cc4c66a329aec7e433d2d1c52a9` | `pr.yml` (Trivy database: saved and restored in job `deps`; restored only, as `actions/cache/restore` at the same SHA, in job `build` since 2026-12-09, PR 3); `release.yml` job `scan` (restore only) | 2026-12-09 |
| `actions/download-artifact` | v8.0.2 (latest release, 2026-10-07; fails on an artifact digest mismatch by default) | `9000827ccba6bdab643e8b6fd33ac0654aef8333` | `release.yml` job `push` (the scanned image tar) | 2026-12-09 |
| AWS CLI v2, curl, jq on the runner | whatever the `ubuntu-24.04` image ships (not pinned; no action added) | runner image | `.github/scripts/ecr-push.sh` in `release.yml` job `push`: OIDC token, AssumeRoleWithWebIdentity, ECR login ([ADR 0021](adr/0021-release-pushes-to-ecr-through-oidc.md)); `ssm-deploy.sh` and `smoke-test.sh` in `deploy.yml` ([ADR 0027](adr/0027-deploy-workflow-and-smoke-test.md)) | 2026-12-17 |

## Dependency updates (Dependabot)

Dependabot is a GitHub service, not something we install, so it has no version to pin. Its
configuration is `.github/dependabot.yml` (format `version: 2`, added 2026-12-10, Phase 2 PR 5,
[ADR 0017](adr/0017-dependency-updates-with-dependabot.md)): weekly, grouped per ecosystem, 7-day
cooldown, for uv (`apps/api`), npm (`apps/web`), the Dockerfile base images, the Compose images
and the GitHub Actions above.

When a Dependabot pull request changes a version listed in this file, the same pull request gets
one `docs:` commit that updates the row here (runbook
[Handling a Dependabot pull request](runbooks/github-settings.md#handling-a-dependabot-pull-request)).
Updated by hand, not by Dependabot: the CI tool images below (they are pinned in the `Makefile`,
which Dependabot does not read), the pre-commit hooks, the `ghcr.io/astral-sh/uv` image and
`uv_build` (they move with `required-version`), and every version Dependabot is told to hold back
(ADR 0017).

## CI tool images

Run by the Makefile with `docker run`, locally and in CI, pinned by the digest of the image index.

| Image | Tag | Digest | Used by | Added |
|---|---|---|---|---|
| `rhysd/actionlint` | `1.7.12` (bundles ShellCheck 0.11.0) | `sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667` | `make lint-workflows` (part of `make lint`) | 2026-12-07 |
| `ghcr.io/gitleaks/gitleaks` | `v8.30.1` (same version as the pre-commit hook and the WSL CLI) | `sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f` | `make scan-secrets`, CI job `secrets` | 2026-12-09 |
| `aquasec/trivy` | `0.77.0` (after the March 2026 compromise of 0.69.4–0.69.6, GHSA-69fq-xp46-6x23; pinned by digest, which the advisory lists as unaffected) | `sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36` | `make scan-deps`, `make scan-config`, `make scan-images` (since PR 3); CI jobs `deps`, `iac` and `build` | 2026-12-09 |
| `hadolint/hadolint` | `v2.16.1` | `sha256:e34c5043282e5d76212d5aff8e0cf002fb9348d6ccf19bd487b4a4675a16ff6d` | `make scan-dockerfiles`, CI job `dockerfile` | 2026-12-09 |
| `anchore/syft` | `v1.57.2` (latest release, 2026-11-16) | `sha256:e97e20b6e6d1699c60296b66ab337941724f9bd06ac279d893eda89601fc4b2a` | `make sbom` (SPDX JSON per image), CI job `build` | 2026-12-09 |
| `anchore/grype` | `v0.122.1` (latest release, 2026-11-18; database schema 6) | `sha256:661583704a253c0448ed63998b5ea2cd9d5a76ee71eedc4aed439b8ce3e93a1c` | `make sbom` (scan of each SBOM, report only), CI job `build` | 2026-12-09 |

Local test only, never on the server: `amazonlinux:2023.12.20261204.0`
(`sha256:386e13524bda53c8d004bb94298afa46ed683b5af2ffbda75f73912de14d6fb9`, the release of the
server's AMI), the target of `make ansible-test` (ADR 0023).

Local test only, never in a workflow or the stack: `registry:3`
(`sha256:29172d09b5bc18e830ee72cb587f969766f6305b479daacab52575e1bbc27469`, Docker's official
registry image, pulled 2026-12-09). It was the throw-away registry on 127.0.0.1 for the local
simulation of the release push (`docs/evidence/p2/pr4-release-simulation.sh`).

Trivy also downloads its vulnerability database (`mirror.gcr.io/aquasec/trivy-db:2`) and check
bundle (`mirror.gcr.io/aquasec/trivy-checks:2`) at scan time, and Grype its own database (schema
6, from Anchore, about 3.6 GB unpacked). These are data, refreshed at least daily, and are
deliberately not pinned: a pinned database would miss new CVEs.

## Reference data

| Data | Version | Source | Used by | Added |
|---|---|---|---|---|
| ISO 4217 currency codes and minor units | List One, published 2026-09-17 (155 circulating currencies) | SIX, the ISO 4217 maintenance agency (`list-one.xml`) | `apps/api/src/paynudge/currencies.py` ([ADR 0007](adr/0007-money-and-invoice-numbers.md)); copied to `apps/web/src/lib/currencies.ts`, kept equal by `currencies.test.ts` ([ADR 0012](adr/0012-invoice-pages-money-input-and-public-page.md), 2026-12-05) | 2026-12-04 |

## Python dependencies (`apps/api`)

Direct dependencies, pinned with `==` in `pyproject.toml`. Every transitive dependency is pinned
with hashes in `apps/api/uv.lock` ([ADR 0002](adr/0002-python-dependencies-with-uv.md)).

| Package | Version | Purpose | Added |
|---|---|---|---|
| fastapi | 0.165.1 | HTTP API framework | 2026-12-03 |
| uvicorn | 0.55.0 | ASGI server that runs the API | 2026-12-03 |
| sqlalchemy | 2.1.9 | Database toolkit and ORM | 2026-12-03 |
| alembic | 1.20.1 | Database migrations | 2026-12-03 |
| psycopg[binary] | 3.3.9 | PostgreSQL driver (binary wheel, so no compiler in the image) | 2026-12-03 |
| pydantic | 2.14.4 | Data validation | 2026-12-03 |
| pydantic-settings | 2.16.4 | Settings from environment variables | 2026-12-03 |
| redis | 8.2.0 | Redis client (readiness check, and the reminder queue since PR 6) | 2026-12-03 |
| prometheus-client | 0.26.0 | `/metrics` in Prometheus format | 2026-12-03 |
| argon2-cffi | 25.1.0 | Argon2id password hashing (FR-01) | 2026-12-03 |
| pyjwt | 2.15.1 | Signs and verifies JWT access and refresh tokens (FR-01) | 2026-12-03 |
| email-validator | 2.4.0 | Email syntax check behind Pydantic's `EmailStr` | 2026-12-03 |
| boto3 | 1.44.18 | Amazon SES v2 API for production email (FR-14, [ADR 0008](adr/0008-email-delivery.md)). Brings botocore 1.44.18, jmespath 1.1.0, s3transfer 0.19.3, python-dateutil 2.9.0.post0, six 1.17.0, urllib3 2.8.0 (all locked in `uv.lock`) | 2026-12-04 |
| uv_build | 0.13.12 | Build backend that packages `paynudge` (build time only) | 2026-12-03 |
| pytest | 9.2.0 | Test runner (dev) | 2026-12-03 |
| pytest-cov | 7.1.0 | Coverage measurement and the 70% gate (dev) | 2026-12-03 |
| httpx | 0.29.0 | HTTP client used by FastAPI's `TestClient` (dev) | 2026-12-03 |
| ruff | 0.17.6 | Python linter and formatter (dev) | 2026-12-03 |

## Node.js dependencies (`apps/web`)

Direct dependencies, pinned exactly in `package.json`. Every transitive dependency is pinned with
an integrity hash in `apps/web/package-lock.json`; the image installs them with
`npm ci --ignore-scripts`, so no package runs an install script.

| Package | Version | Purpose | Added |
|---|---|---|---|
| next | 16.5.0 | Web framework: App Router, Server Actions, `proxy.ts`, standalone output | 2026-12-04 |
| react | 19.3.1 | UI library | 2026-12-04 |
| react-dom | 19.3.1 | Renders React in the browser and on the server | 2026-12-04 |
| typescript | 6.0.3 | Type checker (dev). Not 7.0.2, the newest: `eslint-config-next` 16.5.0 supports `typescript >=4.8.4 <6.1.0` | 2026-12-04 |
| eslint | 9.39.5 | Linter (dev). Not 10.16.0, the newest: `eslint-plugin-import`, `eslint-plugin-jsx-a11y` and `eslint-plugin-react` inside `eslint-config-next` 16.5.0 support ESLint up to 9 only. npm marks 9.x as no longer supported; dev only, never in an image that runs | 2026-12-04 |
| eslint-config-next | 16.5.0 | Next.js lint rules (core web vitals and TypeScript) (dev) | 2026-12-04 |
| @types/node | 26.6.11 | Node.js type definitions (dev) | 2026-12-04 |
| @types/react | 19.3.3 | React type definitions (dev) | 2026-12-04 |
| @types/react-dom | 19.3.0 | React DOM type definitions (dev) | 2026-12-04 |

The web unit tests use Node.js's built-in test runner (`node --test`), which runs TypeScript
directly, so no test library is added.

## Pre-commit hooks (`.pre-commit-config.yaml`)

| Repository | Tag | Commit SHA |
|---|---|---|
| pre-commit/pre-commit-hooks | v6.0.0 | `3e8a8703264a2f4a69428a0aa4dcb512790b2c8c` |
| gitleaks/gitleaks | v8.30.1 | `83d9cd684c87d95d656c1458ef04895a7f1cbd8e` |
| antonbabenko/pre-commit-terraform | v1.109.5 | `b9e409b0fee34ee0eee7e6f6a407061f15032926` |
