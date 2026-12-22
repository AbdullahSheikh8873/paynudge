# 0025. Rollback to a release recorded on the server

- Status: Accepted
- Date: 2026-12-22

## Context
Spec Phase 5 tasks 3 and 4: roll back with `deploy.sh`, and keep the previous release's tag in a file
on the server so that a rollback needs no lookup (P5-AC-03: under 5 minutes). Until now the only record
was `IMAGE_TAG` in `.env`. `deploy.sh` writes that file **before** it knows whether the release becomes
healthy (ADR 0023), so after a failed deployment it names the bad release, and nothing on the server
names the good one.

## Options considered
**Where the record is kept**
1. **Two files in `/opt/paynudge`**: what the spec asks for, no new permission.
2. SSM Parameter Store: readable without the server, but the instance role would need
   `ssm:PutParameter`, and it can only read today.
3. GitHub's deployment history: no use when GitHub is the thing that is down.

**Who decides to roll back**
1. **A person, with one command.** Simple, and the failure stays visible.
2. `deploy.sh` by itself after a failed health check: faster, but it hides the failure behind a
   running site and is one more path to test before the deadline.

## Decision
Option 1 in both cases.

- `release.current` is the last release that became healthy, `release.previous` the one before it.
  Both belong to root and are replaced in one step (`mv`). They are written at the very end of
  `deploy.sh`, after `/healthz` has answered, so a failed deployment never enters them.
- `deploy.sh previous` chooses the target:

  | Situation | How it is recognised | Target |
  |---|---|---|
  | The last deployment failed | `.env` names another release than `release.current` | `release.current` |
  | It was healthy, but the release is bad | they are the same | `release.previous` |

- A rollback from a healthy release uses `release.previous` up. A second `previous` is refused and asks
  for an explicit SHA, so it cannot switch back to the bad release by mistake.
- First run on a server that already runs a release: that release is recorded before the switch, if
  the stack is active.
- `flock` on `/run/paynudge-deploy.lock`: a second deployment at the same time stops at once and
  changes nothing.
- A rollback is an ordinary deployment of an older SHA: same pull from ECR, same health checks.
- `make deploy-test` runs a copy of the script with stand-ins for `aws`, `docker`, `systemctl` and
  `curl`: healthy, failed and rolled-back deployments, the lock, and no secret in the output.

## Consequences
- One command, `sudo /opt/paynudge/deploy.sh previous`, is right in both situations, and the Phase 5
  workflow can call it without knowing which one it is.
- **If the pull fails, nothing was switched and no rollback is needed.** `previous` would then go one
  release further back. The error message and the runbook say so.
- **A rollback cannot cross a database migration.** Every deployment runs `alembic upgrade head` from
  its own image, and an older image does not know a newer revision, so its migrations container would
  fail. No migration is merged before the submission; after that, a release with a migration is
  fixed forward or restored from a backup ([restore.md](../runbooks/restore.md)).
- A rollback changes the images only. The Compose file and the Caddyfile come from the playbook
  (ADR 0023) and are not rolled back.
- After a failed deployment `.env` still names the bad release, so a reboot before the rollback starts
  the bad release again.
- ECR keeps the last 20 releases (ADR 0021), so an explicit SHA can be at most that old.
- With more time: an automatic rollback in the pipeline after a failed smoke test.
