# Phase 5 acceptance — continuous deployment, rollback and incident drill

Checked on 2026-12-24 on branch `docs/p5-evidence` (Phase 5 PR 6), on top of `main` at `d1ace2f` with Phase 5
PRs 1 to 5 (#35 to #39) merged. **All 6 criteria pass.** Files named below are in `docs/evidence/p5/` unless a
path is given.

The owner merged every pull request, ran every command on the server and in AWS, and took every screenshot.
The AI agent ran no `aws` or `ssh` command and no Terraform command except the formatting hook; it checked the files for private
values and wrote this document. The host name, which contains the server's IP, is covered in the screenshots.

## Acceptance criteria (spec Section 6, Phase 5)

| ID | Criterion | Result | Evidence |
|---|---|---|---|
| P5-AC-01 | Merging a visible change to `main` appears on the live site with no manual SSH or `scp` | **Pass** | #39 added a footer. `p5-site-after-deploy.png`: the login page before it; `p5-visible-change-live.png`: the same page with the footer. The release run deployed it through Systems Manager (`p5-release-runs-red-green.png`, release #20) |
| P5-AC-02 | A failing health check causes the pipeline job to fail, and the failure is visible in the run log | **Pass** | INC-002: `p5-inc002-red-run.png` (deploy job red) and `p5-inc002-red-log.png` (`the stack did not become healthy`, then `/healthz` HTTP 502 ten times) |
| P5-AC-03 | Rollback to the previous SHA completes in under 5 minutes and is documented in a runbook | **Pass** | Pipeline, planned test: 57 s for the whole run, 50 s for the job. Pipeline, INC-002: site back after 29 s. Over SSH: 36.5 s. `p5-deploy-runs-rollback.png`, `p5-run-times.txt`, `p5-inc002-drill-output.png`, `p5-pr1-server-test-redacted.txt`. Runbook: [`rollback.md`](../../runbooks/rollback.md) |
| P5-AC-04 | Lead time from merge to live is measured and recorded (target under 15 minutes) | **Pass** | 4 min 12 s (#37) and 4 min 26 s (#39), from the start of the release run to its end with the smoke test passed. `p5-run-times.txt`, `p5-release-runs-red-green.png` |
| P5-AC-05 | `docs/incidents/INC-002-...md` is complete, with a timeline and a recovery time | **Pass** | [`INC-002-failed-release-rollback.md`](../../incidents/INC-002-failed-release-rollback.md): outage 143 s, detection 8 s, rollback 29 s |
| P5-AC-06 | The GitHub `prod` environment shows the deployment history | **Pass** | `p5-deployment-history.png`: six deployments, the failed one included. The environment accepts `main` only (`p5-prod-environment-branch-rule.png`) and holds four secrets (`p5-prod-environment-secrets.png`, names only) |

## Measured numbers

| What | Time (UTC) | Result |
|---|---|---|
| First automatic deployment, merge of #37 | 23 Dec, 22:27:31 to 22:31:43 | 4 min 12 s, deploy job 59 s |
| Manual rollback, `release=previous` | 23 Dec, 22:54:38 to 22:55:35 | 57 s, deploy job 50 s |
| Forward again, by full SHA | 23 Dec, 22:57:24 to 22:58:24 | 60 s, deploy job 52 s |
| INC-002: outage | 24 Dec, 10:11:12 to 10:13:35 | 143 s |
| INC-002: detection | 24 Dec, 10:11:12 to 10:11:20 | 8 s |
| INC-002: rollback | 24 Dec, 10:13:06 to 10:13:35 | 29 s |
| Automatic deployment, merge of #39 | 24 Dec, 10:45:11 to 10:49:37 | 4 min 26 s, deploy job 56 s |

The release runs started about 3 seconds after each merge.

## Spec "Evidence to capture"

| Spec item | Where |
|---|---|
| Screen recording of commit to live | Not in the repository; see "Known gaps" |
| The failed deployment | `p5-inc002-red-run.png`, `p5-inc002-red-log.png`, `p5-inc002-outage.png` |
| The rollback | `p5-deploy-runs-rollback.png`, `p5-inc002-drill-output.png` |
| Timing notes | The table above, `p5-run-times.txt` |

Other files: `p5-site-data-intact.png` (the dashboard after the drill and the fix) and `pr1-local-checks.txt`.

## Phase 5 tasks (spec Section 6) at a glance

| Task | Result | Where |
|---|---|---|
| Deploy from the pipeline through Systems Manager, then a smoke test | Done | #36 and #37, ADRs 0026 and 0027 |
| Rollback with `deploy.sh` and a manual workflow | Done | #35 and #37, ADR 0025 |
| Previous release recorded on the server | Done | #35, `release.current` and `release.previous` |
| Incident drill INC-002 | Done on 2026-12-24 | #38 and #39, INC-002 |
| Lead time for NFR-04 | Done | P5-AC-04 |

## Known gaps (honest list)

- **No screen recording of commit to live is in the repository.** The times and the before and after
  screenshots prove the criterion. The recording belongs in the Phase 7 video.
- **A deployment replaces the containers in place**, so a healthy deployment can also cause a few seconds of
  downtime, and a bad one takes the site down until the rollback (INC-002, action items).
- **The production stack is not started in CI.** That is how INC-002 got through.
- **A rollback cannot cross a database migration** (ADR 0025). None was merged in this phase.
- **GitHub's deployment list names the commit of `main` that the workflow ran on**, not the release a rollback
  restored: deploy #3 shows the title of #38 but put `9e065d0` live.
