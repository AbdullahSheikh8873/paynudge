# Pinned versions

Rule (spec Section 5): use the latest stable release when a tool is added, pin it exactly, record it here.
Raw output: [evidence/p0/tool-versions.txt](evidence/p0/tool-versions.txt).

## Cloud

| Setting | Value | Added |
|---|---|---|
| AWS region (only region used) | `ap-southeast-1` (Singapore) | 2026-12-03 |
| Mandatory tags | `project=paynudge`, `env=prod`, `owner=abdullah-sheikh`, `managed-by=terraform` | 2026-12-03 |

## Local toolchain (WSL 2, Ubuntu 24.04.5 LTS)

| Tool | Version | Source | Added |
|---|---|---|---|
| Docker Engine (client and server) | 29.1.3 | Ubuntu `docker.io` package | 2026-12-03 |
| Docker Compose plugin | **not installed yet** — see runbook | Ubuntu `docker-compose-v2` package | — |
| AWS CLI | 2.36.6 | AWS installer | 2026-12-03 |
| Terraform | 1.17.1 | HashiCorp apt repo (1.17.3 is available; upgrade before Phase 3) | 2026-12-03 |
| Ansible (core) | 2.16.3 | Ubuntu apt | 2026-12-03 |
| Git | 2.43.0 | Ubuntu apt | 2026-12-03 |
| Python | 3.12.3 | Ubuntu apt | 2026-12-03 |
| Node.js (LTS "Lithium") | 26.14.0 | nodejs.org tarball, SHA-256 verified, in `~/.local/opt` | 2026-12-03 |
| npm | 11.21.3 | bundled with Node.js | 2026-12-03 |
| jq | 1.7 | Ubuntu apt | 2026-12-03 |
| GNU Make | 4.3 | Ubuntu apt | 2026-12-03 |
| pipx | 1.4.3 | Ubuntu apt | 2026-12-03 |
| pre-commit | 4.7.0 | `pipx install pre-commit==4.7.0` | 2026-12-03 |
| Gitleaks (standalone CLI) | 8.30.1 | GitHub release tarball, SHA-256 verified, in `~/.local/bin` | 2026-12-03 |

## Pre-commit hooks (`.pre-commit-config.yaml`)

| Repository | Tag | Commit SHA |
|---|---|---|
| pre-commit/pre-commit-hooks | v6.0.0 | `3e8a8703264a2f4a69428a0aa4dcb512790b2c8c` |
| gitleaks/gitleaks | v8.30.1 | `83d9cd684c87d95d656c1458ef04895a7f1cbd8e` |
| antonbabenko/pre-commit-terraform | v1.109.5 | `b9e409b0fee34ee0eee7e6f6a407061f15032926` |
