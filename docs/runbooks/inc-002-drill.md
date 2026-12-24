# Runbook: incident drill INC-002, a release that cannot start

Who: the owner, in WSL, signed in to GitHub (`gh auth status`) and to AWS as in
[terraform-prod-environment.md](terraform-prod-environment.md). The agent never runs these commands.

**Done on 2026-12-24:** the result is in
[INC-002](../incidents/INC-002-failed-release-rollback.md). This page stays as the record of how it was run; the
bad release is reverted, so the block below no longer works.

**The live site goes down on purpose** (spec Phase 5 task 5; P5-AC-02, 03 and 05). Allow 30 minutes
without a break. Avoid 19:00 UTC (backup timer) and 06:00 UTC (security updates).

## What is wrong with the release

The API of this release needs a new setting, `SUPPORT_EMAIL`, when `APP_ENV` is `prod`. Nobody added it
to `deploy/prod/docker-compose.yml`. The unit tests pass, because they set it themselves; CI checks that
the production Compose file is valid, but never starts it. On the server the migrations run (there is
no new one), then the API stops at once with
`RuntimeError: SUPPORT_EMAIL must be set when APP_ENV is prod`.

Rehearsed locally with the production Compose file: `docker compose up --wait` failed after 11 s and
every page answered 502 through Caddy, because the old containers were already replaced. Going back to
the old images brought the site back in 19 s. The server will be slower.

## Do not, from the merge of the drill until its revert (PR 5) is live

- Merge anything except PR 5: no Dependabot pull request, no documentation. Every merge to `main`
  deploys `main`, and `main` holds the bad code.
- Press **Re-run** on the red release run, or deploy the bad SHA by hand.
- Run the rollback twice. After a good rollback a second `previous` goes one release further back.
- Reboot the server or run `make ansible-apply` between the failure and the rollback: `.env` still names
  the bad release.
- "Fix" it by adding `SUPPORT_EMAIL` on the server. The fix is the revert.

## The drill

One block. It stops before the merge and before the rollback until you type the word it asks for, writes
down every time in UTC, and keeps a log in `~/paynudge-evidence/p5-inc-002.raw.txt`. It prints no host
name. Set `KEY` first.

```bash
(
set -uo pipefail
export TZ=UTC
KEY=~/.ssh/CHANGE_ME   # the private key of var.ssh_public_key
BRANCH=drill/inc-002-bad-release
REPO=AbdullahSheikh8873/paynudge
cd /mnt/d/Project-Devops/PayNudge || exit 1
TF="terraform -chdir=infra/terraform/envs/prod"
stop() { echo "STOP: $*"; exit 1; }
now() { date +%s; }
utc() { if [[ -n ${1:-} ]]; then date -d "@$1" +'%F %T UTC'; else echo "not seen"; fi; }
took() { if [[ -n ${1:-} && -n ${2:-} ]]; then echo "$(($2 - $1)) s"; else echo "unknown"; fi; }
ask() { local a=""; until [[ $a == "$1" ]]; do read -rp ">>> type $1 to continue: " a </dev/tty || exit 1; done; }
healthy() { [[ "$(curl -s --max-time 4 "https://$HOST/healthz" 2>/dev/null)" == '{"status":"ok"}' ]]; }
server() { ssh -n -o ConnectTimeout=10 -i "$KEY" ec2-user@"$IP" "$@"; }

echo "== 1. Before: site up, main is live, nothing running, checks green"
IP="$($TF output -raw elastic_ip)" && HOST="$($TF output -raw site_hostname)" \
  && BUCKET="$($TF output -raw backup_bucket_name)" || stop "no Terraform output: sign in to AWS"
healthy || stop "the site does not answer before the drill"
GOOD="$(gh api "repos/$REPO/commits/main" --jq .sha)" || stop "GitHub does not answer"
LIVE="$(server 'sudo sed -n s/^IMAGE_TAG=//p /opt/paynudge/.env; sudo cat /opt/paynudge/release.current')" || stop "no SSH"
[[ $LIVE == "$GOOD"$'\n'"$GOOD" ]] || stop "the live release is not main; deploy main first"
[[ -z "$(gh run list --repo "$REPO" --branch main --limit 10 --json status --jq '.[] | select(.status != "completed") | .status')" ]] \
  || stop "a workflow is still running on main"
gh pr checks "$BRANCH" --repo "$REPO" || stop "a check of the drill PR is not green"
echo "good release: $GOOD"

echo "== 2. Backup"
server "sudo systemctl start paynudge-backup" || stop "the backup failed: no drill"
LINE="$(server "sudo journalctl -u paynudge-backup --since '-10min' --no-pager --output cat" | grep '^backup: uploaded' | tail -n 1)"
[[ $LINE =~ (postgres/[^ ]+\.dump) ]] || stop "the journal shows no upload"
echo "$LINE"
aws s3api head-object --region ap-southeast-1 --bucket "$BUCKET" --key "${BASH_REMATCH[1]}" \
  --query '[LastModified,ContentLength]' --output text 2>/dev/null || stop "the backup is not in S3"

echo "== 3. Merge the bad release (the site goes down about 4 minutes later)"
echo "Open the site in a private browser window now, ready for the screenshot."
ask merge
gh pr merge "$BRANCH" --repo "$REPO" --rebase || stop "not merged"
MERGED="$(date -d "$(gh pr view "$BRANCH" --repo "$REPO" --json mergedAt --jq .mergedAt)" +%s)"
echo "merged: $(utc "$MERGED")"
BAD=""; RUN=""; DOWN=""; RESULT=""; RED=""
for ((i = 0; i < 450; i++)); do
  if [[ -z $DOWN ]] && ! healthy; then sleep 1; healthy || { DOWN="$(now)"; echo "site down: $(utc "$DOWN")"; }; fi
  if ((i % 5 == 0)); then
    [[ -n $BAD ]] || BAD="$(gh pr view "$BRANCH" --repo "$REPO" --json mergeCommit --jq '.mergeCommit.oid // empty')"
    [[ -n $RUN || -z $BAD ]] || RUN="$(gh run list --repo "$REPO" --workflow release.yml --commit "$BAD" --limit 1 --json databaseId --jq '.[].databaseId')"
    if [[ -n $RUN ]]; then
      RESULT="$(gh run view "$RUN" --repo "$REPO" --json status,conclusion --jq 'select(.status == "completed") | .conclusion')"
      [[ -z $RESULT ]] || break
    fi
  fi
  sleep 3
done
echo "release run: ${RESULT:-no result after 25 minutes}  https://github.com/$REPO/actions/runs/$RUN"
STEP="$(gh api "repos/$REPO/actions/runs/$RUN/jobs" --jq '.jobs[].steps[] | select(.conclusion == "failure") | .completed_at + " " + .name' | sort | head -n 1)"
[[ -z $STEP ]] || RED="$(date -d "${STEP%% *}" +%s)"
echo "first red: $(utc "$RED")  ${STEP#* }"
[[ $STEP == *"Run deploy.sh"* ]] || stop "the deploy step did not fail as planned. Look at the run. Roll back only if the site is down"
healthy && stop "the deploy step failed, but the site answers. Look at the run before anything else"
echo "-- what the server says"
server "sudo docker logs --tail 1 paynudge-api-1 2>&1; sudo docker ps -a --format '{{.Names}}  {{.Status}}'"

echo "== 4. Screenshots 1 to 3 now (list below the block), then roll back"
ask rollback
ROLL="$(now)"
until gh workflow run deploy.yml --repo "$REPO" --ref main -f release=previous; do echo "not accepted, trying again"; sleep 3; done
echo "rollback started: $(utc "$ROLL")"
BACK=""; ok=0
for ((i = 0; i < 300; i++)); do
  if healthy; then ((ok++)) || BACK="$(now)"; else ok=0; BACK=""; fi
  ((ok < 3)) || break
  sleep 2
done
echo "site back: $(utc "$BACK")"
[[ -n $BACK ]] || stop "the site is not back: use the SSH rollback in docs/runbooks/rollback.md"
RUN2="$(gh run list --repo "$REPO" --workflow deploy.yml --event workflow_dispatch --limit 1 --json databaseId --jq '.[].databaseId')"
gh run watch "$RUN2" --repo "$REPO" --exit-status >/dev/null || echo "WARNING: the rollback run is not green"
echo "rollback run: https://github.com/$REPO/actions/runs/$RUN2"
[[ "$(server 'sudo cat /opt/paynudge/release.current; sudo sed -n s/^IMAGE_TAG=//p /opt/paynudge/.env')" == "$GOOD"$'\n'"$GOOD" ]] \
  && echo "live again: $GOOD" || echo "WARNING: the live release is not $GOOD"

echo "== 5. Times for INC-002 (UTC)"
echo "merged            $(utc "$MERGED")"
echo "site down         $(utc "$DOWN")"
echo "first red         $(utc "$RED")"
echo "rollback started  $(utc "$ROLL")"
echo "site back         $(utc "$BACK")"
echo "outage $(took "$DOWN" "$BACK"), detection $(took "$DOWN" "$RED"), rollback $(took "$ROLL" "$BACK") (target: under 300 s)"
echo "DRILL DONE"
) 2>&1 | tee ~/paynudge-evidence/p5-inc-002.raw.txt
```

"Site down" is accurate to about 5 seconds and "site back" to about 2. "First red" is when GitHub says the
deploy step ended; the run turns red up to a minute later, after the smoke test.

If the block stops or you close the terminal **while the site is down**, roll back at once:

```bash
gh workflow run deploy.yml --ref main -f release=previous
```

## Screenshots

Save in `~/paynudge-evidence`. The host name contains the server's IP: cover it wherever it appears.

| # | When | What | File |
|---|---|---|---|
| 1 | During the outage | The browser with the 502 error and the clock of the computer. Cover the host name in the address bar, the tab **and the text of the error page** | `p5-inc002-outage.png` |
| 2 | During the outage | The red release run: `scan` and `push` green, `deploy / deploy to prod` red | `p5-inc002-red-run.png` |
| 3 | During the outage | The log of that job: `the stack did not become healthy`, and the failed smoke test | `p5-inc002-red-log.png` |
| 4 | After the rollback | The green run `deploy previous` | `p5-deploy-runs-rollback.png` |
| 5 | After the rollback | The repository's front page → **Deployments** → `prod`: the failed deployment and the rollback (P5-AC-06) | `p5-deployment-history.png` |

Screenshots 2 and 3 can also be taken later; screenshot 1 cannot.

## Afterwards

Log in once in the browser. Then PR 5 reverts the bad commit, before anything else is merged.
