# PayNudge

A small invoicing web application that reminds clients automatically until an invoice is paid,
built to demonstrate production DevOps practice on AWS.

> **Status:** Phase 0 — setup and foundations. Nothing is deployed yet.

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
