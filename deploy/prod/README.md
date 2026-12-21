# deploy/prod: the production stack

Runs on the EC2 instance from `/opt/paynudge` ([ADR 0022](../../docs/adr/0022-production-compose-stack-and-caddy.md)).
The Ansible playbook copies these files there, and `deploy.sh` writes `.env` and starts the stack
([ADR 0023](../../docs/adr/0023-ansible-server-setup-and-deploy-script.md),
runbook [first-deploy.md](../../docs/runbooks/first-deploy.md)).

| File | What |
|---|---|
| `docker-compose.yml` | Caddy, web, api, worker, scheduler, the one-shot migrations, PostgreSQL, Redis, and the one-shot `caddy-volumes` that gives Caddy's volumes to its non-root UID 10002 (ADR 0024). Images from ECR by the full git SHA. Only Caddy publishes ports (80, 443) |
| `Caddyfile` | HTTPS for `APP_HOST`; `/healthz` and `/api/*` to the API, the rest to web; security headers; `/metrics` refused. Production Let's Encrypt certificates; the first deployment used staging (ADR 0023) |
| `.env.example` | The names of the values in `.env`, with placeholders only. On the server `deploy.sh` (Phase 4 PR 4) writes `.env` with mode `0600` from SSM Parameter Store |
| `compose.local-test.yml`, `local-test.sh` | Local test only, never copied to the server |

```
browser ──443/80──▶ caddy ──frontend──▶ web ──▶ api ──backend──▶ postgres, redis
                      │                          ▲  └─egress──▶ SES, instance role
                      └──────── /api/*, /healthz ┘
worker: backend + egress     scheduler, migrations: backend only
```

`frontend` and `backend` are internal networks: web, the scheduler, migrations, PostgreSQL and
Redis cannot reach the internet or the instance metadata service.

## Local test (no AWS)

Run inside WSL from the repository root. The development stack uses the same subnet, so stop it
first; `make down` keeps its volumes.

```bash
make down              # the development stack (its data is kept)
make build             # paynudge-{api,worker,web}:local
make prod-local-up     # creates deploy/prod/.env.local-test (random test values, ignored by Git)
make prod-local-check  # PASS/FAIL per check, then the e2e flow through Caddy over HTTPS
make backup-test       # backup.sh against this stack (AWS stand-ins), then a restore of the dump
make prod-local-down   # removes the test containers and their volumes
```

- Site: <https://paynudge.localhost:8443>. The certificate comes from Caddy's local CA, so the
  browser warns; `make prod-local-check` verifies it with Caddy's root certificate instead.
- Mailpit: <http://localhost:8025>.
- Other ports: `PRODTEST_HTTP_PORT`, `PRODTEST_HTTPS_PORT`, `PRODTEST_MAILPIT_PORT`. Another image
  tag: `IMAGE_TAG=<tag> make prod-local-up`.

Not covered locally: the Let's Encrypt certificate, delivery through SES and the browser's real
address behind Docker's port mapping. Those are checked on the server (P4-AC-02, P4-AC-03).
