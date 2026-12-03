# 0003. Local development secrets are generated, never committed

- Status: Accepted
- Date: 2026-12-03

## Context
The local stack needs a few secrets (now the PostgreSQL password; later the JWT signing key).
NFR-01 requires the stack to start from a clean clone with one command, and `CLAUDE.md` rule 4
forbids writing any secret into a file in the repository, even as an example.

## Options considered
1. **Fixed development passwords in `docker-compose.yml`** — simplest, but a committed secret,
   it trains bad habits, and Gitleaks would rightly flag it.
2. **Ask the developer to copy `.env.example` and fill it in by hand** — no committed secret, but
   breaks "one command" and invites weak values such as `password`.
3. **Generate the values on first run** — `deploy/local/.env.example` lists every variable with
   `CHANGE_ME` placeholders; `make env` (run by `make up`, `make test` and `make lint`) copies
   it to `deploy/local/.env` and replaces each placeholder with `openssl rand -hex 32`.

## Decision
Option 3, implemented in `deploy/local/init-env.sh`. It only adds missing keys and never changes
an existing value, so later pull requests can add variables (for example `JWT_SECRET`) and the
next `make up` tops the file up. The file is ignored by Git (`.gitignore`: `.env`).

## Consequences
- Every clone has its own random local secrets; none exist in Git history.
- Compose refuses to start with a clear message if `.env` is missing a required value.
- The script sets mode 600, but on the Windows drive (`/mnt/d`) WSL does not apply Unix
  permissions, so the file shows as 777 there. This is acceptable for throw-away local values.
  Production does not use this mechanism: its secrets come from SSM Parameter Store and its
  `.env` is written by Ansible with mode 0600 on an ext4 volume (SEC-06, Phases 3–4).
