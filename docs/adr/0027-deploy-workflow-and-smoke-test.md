# 0027. The deploy workflow and its smoke test

- Status: Accepted
- Date: 2026-12-22

## Context
Spec Phase 5 tasks 1 to 3: after the scans, the release pipeline deploys by itself, fails when the
deployment or the live site fails, and can also deploy any release by hand. The server side exists:
`deploy.sh` (ADR 0025), the deploy role and the SSM document (ADR 0026).

## Options considered
**Where the deploy job lives**
1. A job in `release.yml` and a second copy for manual runs: two versions of the same steps.
2. `workflow_run`, started when a release ends: it runs in a separate run, so a release can look green
   while its deployment failed.
3. **One reusable workflow, `deploy.yml`**, called by `release.yml` and started by hand for a rollback.

**After a failed smoke test**
1. **Fail the job; a person rolls back** with a manual run (`previous`).
2. Roll back automatically: more to test before the deadline, and it hides the failure (ADR 0025).

## Decision
Option 3, then option 1.

- **What is deployed:** `release.yml` passes `github.sha`, the commit whose images it has just built,
  scanned and pushed; the deploy job needs all three pushes. By hand: a full 40-character SHA or
  `previous`. Tags are immutable in ECR, so a SHA always means the scanned image.
- **Main only, checked four times:** no `pull_request` trigger; the script refuses another branch; the
  `prod` environment accepts deployments from `main` only; the role's trust policy compares both.
- **The environment `prod`** records each deployment (P5-AC-06) and holds the four secrets:
  `AWS_DEPLOY_ROLE_ARN`, `APP_HOST`, `SMOKE_EMAIL`, `SMOKE_PASSWORD`. The first two are not credentials;
  they are secrets because they contain the account ID and the server's IP, and the logs are public. No
  approval step (owner's decision).
- **`ssm-deploy.sh`** passes only when exactly one server ran the command, the status is `Success`, and
  `deploy.sh` says that the requested release is live. The command must reach the server within 60
  seconds, so it can never start later by surprise.
- **`smoke-test.sh`** runs on the GitHub runner, over the public internet with the certificate checked:
  `/healthz`, a login, and `GET /api/v1/clients` with the token. The login needs PostgreSQL and Redis,
  which `/healthz` does not check. It also runs after a failed deployment, to show whether visitors
  still have a working site; the job stays red.
- **A dedicated smoke-test user** with no clients or invoices, so it never causes an email. Its random
  password exists only in GitHub and, hashed, in the database.
- **Public logs:** the server's output is printed with account IDs and IPv4 addresses hidden and a prefix
  on every line. The smoke test prints status codes only. The password and the token reach curl through
  private files.
- One deployment at a time (`deploy-prod`), on top of the lock in `deploy.sh`.
- `make deploy-workflow-test` runs both scripts with stand-ins for `aws` and `curl`.

## Consequences
- **Every merge to `main` now changes the live site**, also a merge that only touches documentation. The
  containers are recreated, so the site can be away for some seconds.
- A merge after a rollback deploys `main` again. The bad commit must be reverted first (rollback runbook).
- The smoke test cannot see which release answers, because the API does not publish its version. That
  check is in `ssm-deploy.sh`, through the server's own record.
- Cancelling the GitHub run does not stop a command that already runs on the server.
- The Compose file, the Caddyfile and `deploy.sh` still come from the playbook (ADR 0023).
- If someone deletes the smoke-test user, or a restored backup is older than it, every deployment is red
  until the user and its two secrets are created again.
- With more time: publish the release SHA in a response header, and compare it in the smoke test.
