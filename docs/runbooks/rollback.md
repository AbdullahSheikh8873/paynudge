# Runbook: roll back a bad release

Who: the owner, in WSL, from the repository root, signed in to AWS as in
[terraform-prod-environment.md](terraform-prod-environment.md). The agent never runs these commands.
Why it works this way: [ADR 0025](../adr/0025-rollback-from-recorded-releases.md). Target: under
5 minutes (P5-AC-03).

**The repository is public**: the host name contains the server's IP. Redact output before it goes
into `docs/evidence/`, and never run `docker compose config` on the server.

```bash
TF="terraform -chdir=infra/terraform/envs/prod"
IP="$($TF output -raw elastic_ip)"
HOST="$($TF output -raw site_hostname)"
KEY=~/.ssh/CHANGE_ME   # the private key of var.ssh_public_key
```

## 1. Is a rollback the right thing?

| What you see | Do this |
|---|---|
| `the stack did not become healthy`, or `/healthz does not answer through Caddy` | Roll back (step 2) |
| The deployment was green, but the site misbehaves | Roll back (step 2) |
| `pulling the images ... failed; the running release was not touched` | **Do not roll back.** The old release still runs; check the release run and ECR |
| `another deployment is running` | Wait for it to end, then look again |
| The bad release contained a database migration | **Do not roll back**: the older image cannot run against the newer schema. Fix forward, or restore a backup ([restore.md](restore.md)) |

## 2. Roll back

**With the pipeline** (no SSH, recorded in the deployment history): Actions → **deploy** → **Run
workflow** → branch `main`, release `previous` → **Run workflow**. Or from WSL:

```bash
gh workflow run deploy.yml --ref main -f release=previous
gh run list --workflow deploy.yml --limit 1        # then: gh run watch <run ID>
```

If a release is still deploying, this run waits for it. An explicit full SHA works as well as `previous`.

**Without GitHub**, over SSH:

```bash
time ssh -i "$KEY" ec2-user@"$IP" "sudo /opt/paynudge/deploy.sh previous"
```

`previous` returns to the last healthy release if the last deployment failed, and to the release before
it if the last deployment was healthy. Expected end:

```
deploy: release <SHA> is live: /healthz answers through Caddy (<n> s)
```

To choose the release yourself, or when `previous` answers `give an explicit SHA`:

```bash
gh run list --workflow release.yml --branch main --status success --limit 10 --json headSha,createdAt,displayTitle
ssh -i "$KEY" ec2-user@"$IP" "sudo /opt/paynudge/deploy.sh <full 40-character SHA>"
```

ECR keeps the last 20 releases.

## 3. Check

```bash
curl -fsS "https://$HOST/healthz"; echo      # {"status":"ok"}
ssh -i "$KEY" ec2-user@"$IP" "sudo grep ^IMAGE_TAG= /opt/paynudge/.env; sudo grep . /opt/paynudge/release.*; sudo docker ps --format '{{.Names}}  {{.Status}}'"
```

`IMAGE_TAG` and `release.current` name the same SHA, and every container is `healthy`. Log in once in
the browser as well: `/healthz` does not check the database.

## 4. Afterwards

- **Revert the bad commit on `main` in a pull request before merging anything else.** The rollback
  changed the server, not `main`: the next release would bring the bad change back.
- Do not reboot the server between a failed deployment and the rollback: `.env` still names the bad
  release until then.
- Write down the times (UTC): merged, detected, rollback started, service back.

## If SSH does not work

Your home IP has probably changed. Open a shell in the browser instead: AWS console → EC2 → the instance
→ **Connect** → **Session Manager**, then `sudo /opt/paynudge/deploy.sh previous`.

## Test on the server (once, after Phase 5 PR 1)

```bash
git switch main && git pull
make ansible-apply && make ansible-apply                     # second run: changed=0
SHA="$(gh run list --workflow release.yml --branch main --status success --limit 1 --json headSha --jq '.[0].headSha')"
ssh -i "$KEY" ec2-user@"$IP" "sudo /opt/paynudge/deploy.sh $SHA"
time ssh -i "$KEY" ec2-user@"$IP" "sudo /opt/paynudge/deploy.sh previous"
ssh -i "$KEY" ec2-user@"$IP" "sudo /opt/paynudge/deploy.sh $SHA"     # forward again
```

The first deployment also prints `no release was recorded yet; recorded the running one`. Keep the raw
output in `~/paynudge-evidence`.
