# 0023. Server setup with Ansible over SSH, and deploy.sh with the instance role

- Status: Accepted
- Date: 2026-12-17

## Context
Spec Phase 4 task 1: an Ansible playbook configures the EC2 instance (Docker, the app user and
`/opt/paynudge`, a systemd unit that starts the stack on boot, `deploy.sh`), and task 4 runs a first
deployment. P4-AC-01: a second run reports zero changes. P4-AC-04: a reboot brings the stack back.
P4-AC-05: `.env` is mode `0600`, owned by the app user, with no secret from Git. The owner decided
earlier (Phase 4 plan, 2026-12-17): Amazon's `docker` package instead of Docker's official
repository, which does not support Amazon Linux 2023; no `logrotate`, Docker's own log rotation;
SSH hardening and automatic updates in PR 5. Constraints: the agent never runs `aws`, `terraform`
or `ssh` against the server; the repository is public, so no IP, account ID or email in it.

## Options considered
**How Ansible reaches the server**
1. **SSH from the owner's machine**: port 22 is open to the owner's `/32` only (ADR 0019), the key
   is already in `~/.ssh`. Nothing new.
2. The `community.aws.aws_ssm` connection: no open port, but it needs an S3 bucket for file
   transfers, the `community.aws` collection and boto3 on the control node.

**Where the app's settings come from on the server**
1. An Ansible template for `.env`: the playbook would have to read SSM, so the owner's machine
   would hold the secrets.
2. **`deploy.sh` reads SSM through the instance role** at every deployment: the secrets go only
   from SSM to the server. Phase 5 calls the same script through `ssm send-command`.

## Decision
SSH option 1 and settings option 2.

**Playbook** (`infra/ansible`, three roles, `ansible.builtin` modules only, so no collection is
installed or pinned):
- `docker`: the Amazon Linux `docker` package (25.0.18 in the AMI's release 2023.12.20261204, which
  AL2023 locks its repositories to); the Docker Compose plugin 2.40.3 binary, downloaded by
  `get_url` and refused unless its SHA-256 matches the release's own checksum; `daemon.json` with
  the `json-file` driver, 10 MB × 3 files per container.
- `swap`: a 2 GB `/swapfile` (mode `0600`, in `/etc/fstab`), `vm.swappiness = 10`. The t3.small has
  2 GB of memory for eight containers.
- `paynudge`: system user `paynudge` (no shell, no home, in the `docker` group); `/opt/paynudge`
  owned by root, group `paynudge`, mode `0750`; the Compose file and Caddyfile copied from the
  checkout the playbook runs from; `deploy.sh` (root only, `0700`); `paynudge.service`.
- The inventory (Elastic IP, key path) is `infra/ansible/inventory.yml`, ignored by Git; the
  repository has `inventory.example.yml`. The host alias `paynudge-prod`, not the IP, appears in
  Ansible's output.

**`paynudge.service`**: `Type=oneshot`, `RemainAfterExit`, runs as `paynudge`;
`ExecStart` and `ExecReload` are `docker compose up --detach --wait --remove-orphans`, `ExecStop` is
`docker compose stop`; `ConditionPathExists=/opt/paynudge/.env`, so before the first deployment
the boot does nothing. On boot the unit, not Docker's restart policy, brings the stack back
(`stop` at shutdown leaves the containers stopped, so Docker does not restart them by itself).

**`deploy.sh <full SHA>`**, run as root:
1. Region and Elastic IP from the instance metadata (IMDSv2); the account ID from
   `sts get-caller-identity`. The sslip.io name is built from the Elastic IP.
2. `POSTGRES_PASSWORD`, `JWT_SECRET` and `EMAIL_FROM` from `/paynudge/prod/`, one call each.
3. The new environment goes to a temporary file in `/opt/paynudge` (`umask 077`, owner `paynudge`,
   `0600`), written with the `printf` builtin, so no value is a process argument.
4. `docker login` to ECR with a throw-away `DOCKER_CONFIG`, `docker compose pull --quiet` with the
   new file, logout. **Pulling comes before the switch**: if the release is not in ECR, the running
   stack and its `.env` stay as they were.
5. `mv` the file to `.env` (atomic), then `systemctl reload-or-restart paynudge`; `--wait` makes the
   script fail if a container does not become healthy. The migrations container runs first because
   the API depends on its successful exit.
6. `/healthz` through Caddy on this machine, with up to 2 minutes for the first certificate.
- No `set -x` and never `docker compose config`, which prints every value. The script's own output
  names neither the account ID nor the IP; Docker's error messages may name the registry host.

**SSM parameters**: `POSTGRES_PASSWORD`, `JWT_SECRET`, `EMAIL_FROM`, all `SecureString`, created by
the owner with the CLI, the two secrets with `$(openssl rand -hex 32)` inside the command, without
`--overwrite` (a second run fails instead of changing the database password under an existing
volume). The spec's `DATABASE_URL`, `SES_SMTP_USER` and `SES_SMTP_PASSWORD` are not used (ADR 0008,
ADR 0022).

**Docker 25 and the Compose file.** `gw_priority`, set on Caddy's `edge` network in PR 3, needs
Docker 28.1 (API 1.48); Amazon Linux ships 25. It is removed: an internal network never provides a
default gateway, so `edge` is Caddy's only possible default route anyway.

**Let's Encrypt staging first.** The Caddyfile sets `acme_ca` to Let's Encrypt's staging directory
for the first deployment, so failed attempts do not use up the production rate limits. Once a
staging certificate is issued, one separate commit removes the line. Done on 2026-12-17: the owner
saw a `(STAGING)` issuer on the server, and the line was removed. Caddy stores certificates per CA,
so it then requests a production certificate instead of reusing the staging one.

**Testing without the server.** `make ansible-test` runs the playbook twice against an
`amazonlinux:2023.12.20261204.0` container (the AMI's release) through the `community.docker`
connection, which is installed with Ansible on the control node and used only by this test. The
second run must report `changed=0`. Steps that need systemd, a running Docker daemon or swap are
skipped there (`paynudge_container_test`). `make ansible-check` runs the syntax check and
shellcheck.

## Consequences
- P4-AC-01 is checked locally on every change and on the server by the owner's second run.
- **The `docker` group is root-equivalent**: the unit runs as `paynudge` so that `.env` belongs to
  the app user (P4-AC-05), not to keep it from root. The isolation that matters is in the containers
  (non-root, no capabilities, read-only, ADR 0022).
- **The Compose file and Caddyfile on the server are the ones of the checkout the playbook last ran
  from**, not of the deployed release. A change to them needs a playbook run; Phase 5 may fetch them
  with the release instead.
- `.env` holds values that also appear in Git (the region, the release SHA); every secret in it
  comes only from SSM.
- The first SSH connection trusts the host key it is shown (the runbook shows how to compare it with
  the instance's console output). After a destroy and re-apply the key changes.
- Docker 25 is no longer supported upstream; Amazon maintains its own package. A newer Docker would
  mean Docker's static binaries, unpinned by a package manager: not worth it for this project.
- SSH password login off and automatic security updates come in PR 5 (SEC-15), with the backup:
  done in [ADR 0024](0024-server-hardening-and-database-backups.md), which also lets dnf follow the
  newest Amazon Linux release instead of the AMI's.
- Changing a parameter in SSM takes effect at the next `deploy.sh`. Changing `POSTGRES_PASSWORD`
  does not change the password of an existing database volume.
