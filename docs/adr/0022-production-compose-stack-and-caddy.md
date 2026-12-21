# 0022. The production Compose stack: four networks, Caddy in front, tested locally

- Status: Accepted
- Date: 2026-12-17

## Context
Spec Phase 4 tasks 2 and 3: `deploy/prod/docker-compose.yml` runs the local services minus Mailpit,
plus Caddy, with images from ECR by SHA tag; only Caddy publishes host ports (P4-AC-06); the
Caddyfile serves `paynudge-<ip-with-dashes>.sslip.io` with automatic HTTPS, sends `/api/*` to the
API and everything else to web, adds security headers, and never exposes `/metrics`. Earlier
decisions add four constraints:

- **ADR 0013:** Caddy and web need fixed addresses, the API trusts `X-Forwarded-For` only from those
  two, and Caddy keeps its default of replacing any `X-Forwarded-For` a browser sends.
- **ADR 0020:** with metadata hop limit 2, every container that can leave its Docker network can use
  the instance role (ECR pull, `/paynudge/prod/*`, backup upload, SES). Only `api` and `worker` need
  it, for SES.
- **ADR 0021:** the account ID stays out of the repository, so the ECR registry is not written down.
- The EC2 instance stays stopped until PR 4 (Ansible and `deploy.sh`), so this stack must be tested on
  the developer machine, with no AWS access.

## Options considered
**Networks**
1. **One network, as locally.** Simple, but web, Caddy, the scheduler, PostgreSQL and Redis could
   all reach the internet and the instance role.
2. **Two networks: an internal one for PostgreSQL and Redis, a normal one for the rest.** Meets the
   letter of the task, but web, the internet-facing container, keeps a route to the instance role.
3. **Four networks, each container on only the ones it needs.** A few more lines of Compose; a
   container with no route out cannot use the role at all.

**Running the production file locally**
1. **Edit a copy for local use.** Drifts from the real file.
2. **An override file with only the differences** (`compose.local-test.yml`): local images instead
   of ECR, Mailpit instead of SES, other host ports. The networks, addresses, Caddyfile and hardening
   are the production ones.

## Decision
Network option 3 and local-test option 2.

| Network | Internal | Members | Why |
|---|---|---|---|
| `edge` | no | caddy | published ports 80/443, Let's Encrypt |
| `frontend` | yes | caddy (`10.89.0.11`), web (`10.89.0.10`), api | Caddy to web and api; web to api. Subnet `10.89.0.0/24`, dynamic range `.128/25` (ADR 0013) |
| `backend` | yes | postgres, redis, migrations, api, worker, scheduler | the data stores, unreachable from Caddy and web |
| `egress` | no | api, worker | the SES API and the instance role (ADR 0020) |

- `TRUSTED_PROXY_IPS=10.89.0.10,10.89.0.11`. Caddy has `gw_priority: 1` on `edge`, so its default
  route and published ports use that network. **Removed on 2026-12-17 by
  [ADR 0023](0023-ansible-server-setup-and-deploy-script.md)**: `gw_priority` needs Docker 28.1 and
  Amazon Linux ships Docker 25; an internal network never provides a default gateway, so `edge` is
  the default route without it.
- `egress` is separate from `edge` on purpose: if Caddy and api shared two networks, Docker's DNS
  could answer `api` with the address on the other one, and Caddy's requests would come from an
  address the API does not trust.
- **Images:** `${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/paynudge/<name>:${IMAGE_TAG}`,
  every part required (`${VAR:?}`), so a missing value stops Compose instead of pulling a wrong
  image. Caddy is `caddy:2.11.9-alpine`, PostgreSQL and Redis the local images, all by digest.
- **Values:** `.env.example` names them with `CHANGE_ME`. The secrets (`POSTGRES_PASSWORD`,
  `JWT_SECRET`) come from SSM Parameter Store through `deploy.sh` (PR 4). The application reads
  separate `DB_*` settings, so there is no `DATABASE_URL` parameter as spec Phase 3 task 3 lists, and
  no SMTP parameters (ADR 0008).
- **Caddyfile:** `/healthz` and `/api/*` (prefix stripped, so `/api/v1/...` reaches `/v1/...`) go to
  `api:8000`, everything else to `web:3000`. `/metrics`, `/metrics/*`, `/api/metrics` and
  `/api/metrics/*` get 404 from Caddy itself, on top of ADR 0004 (metrics on port 9100, never
  proxied). Headers: HSTS one year (no `includeSubDomains`, no preload: `sslip.io` is a shared
  domain), `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`;
  `Server` and `X-Powered-By` removed. HTTP/1.1 and HTTP/2 only: the security group opens 443/tcp,
  not UDP, so HTTP/3 would only make browsers wait. No access log, because paths contain the public
  invoice tokens.
- **Caddy runs as root inside its container**, the image's default, so it owns its `/data` volume
  (certificates, ACME account), but with every capability dropped, `no-new-privileges` and a
  read-only root filesystem. Binding 80/443 needs no capability: Docker sets
  `net.ipv4.ip_unprivileged_port_start=0` in each container. **Changed on 2026-12-21 by
  [ADR 0024](0024-server-hardening-and-database-backups.md)**: Caddy runs as UID 10002, and a
  one-shot `caddy-volumes` service gives it the two volumes.
- **Local test** (`make prod-local-up`, `make prod-local-check`, `make prod-local-down`): project
  `paynudge-prodtest`, `APP_HOST=paynudge.localhost` (Caddy then signs with its own local CA, with no
  change to the Caddyfile), Caddy on `127.0.0.1:8081/8443`, Mailpit on `egress`. The check script
  verifies routing, headers, the redirect, TLS against Caddy's root certificate, published ports,
  network isolation, and runs the Phase 1 e2e smoke check through Caddy over HTTPS.
- `make config` (CI job `test`) now validates the production file with the `.env.example` values,
  and the local-test override. Dependabot watches `/deploy/prod` together with `/deploy/local`.

## Consequences
- P4-AC-06 holds by construction: `docker compose config` of the production file lists ports only for
  caddy (checked by `make prod-local-check`).
- web, Caddy's backends, the scheduler, migrations, PostgreSQL and Redis have no route out of the
  machine and cannot use the instance role. **Caddy and api/worker still can** (Caddy needs the
  internet for Let's Encrypt). Blocking `169.254.169.254` for Caddy's network needs a host firewall
  rule; considered for PR 5 (hardening).
- The development stack and the local test use the same subnet, so only one runs at a time
  (`local-test.sh up` refuses while `paynudge_default` exists).
- The local test proves the topology, the Caddyfile and the email path with SMTP. It cannot prove the
  Let's Encrypt certificate, SES delivery or the real client address behind Docker's port mapping:
  those are checked on the server in PR 4 (P4-AC-02, P4-AC-03).
- Mailpit is pinned in two files; Dependabot may update them in one pull request or two.
- Running Caddy as a non-root user needs its volumes owned by that user (an init step or a
  pre-created directory): left to PR 5. Done with an init step in
  [ADR 0024](0024-server-hardening-and-database-backups.md).
- Swagger at `/api/docs` loads `/openapi.json` without the `/api` prefix, so it does not work
  through Caddy. The JSON API itself does; Swagger stays a local tool.
