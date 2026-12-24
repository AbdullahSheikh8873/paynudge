# INC-002: Release that could not start, rolled back from the pipeline (drill)

- Type: deliberate drill on the live site (spec Phase 5 task 5), not an accident
- Date: 2026-12-24 · Severity: full outage of the site for 143 seconds
- Bad release: [#38](https://github.com/AbdullahSheikh8873/paynudge/pull/38), `main` at `1a068ff`.
  Fix: [#39](https://github.com/AbdullahSheikh8873/paynudge/pull/39), `main` at `d1ace2f`
- Acceptance criteria: P5-AC-02, P5-AC-03, P5-AC-05
- Runbooks used: [inc-002-drill.md](../runbooks/inc-002-drill.md), [rollback.md](../runbooks/rollback.md)

## Summary
A release whose API needed a new setting, `SUPPORT_EMAIL`, was merged with every check green. The
production configuration did not have that setting, so the API stopped as soon as it started. For
**2 min 23 s** every visitor got `HTTP ERROR 502`: no login, no invoices, no public invoice links. The
deploy job turned red 8 seconds after the site went down. The owner started a rollback from GitHub Actions
and the site was back 29 seconds later. No data was lost, and no SSH was needed for the rollback.

## Timeline (UTC, 2026-12-24)
| Time | Event |
|---|---|
| 10:05:19 | Backup taken before the drill, 15079 bytes, seen in S3 |
| 10:07:24 | **Change introduced:** #38 merged with all seven checks green |
| 10:07:27 | Release run 51562221258 starts. All three images pass the scan and are pushed |
| 10:10:48 | The deploy step starts on the server |
| 10:11:12 | **Site down:** first failed request to `/healthz` |
| 10:11:20 | **Detected:** the step "Run deploy.sh on the server through Systems Manager" fails: `the stack did not become healthy` |
| 10:11:54 | The smoke test fails too, after 10 answers of HTTP 502 |
| 10:11–10:13 | Cause read from the API container's log. Held on purpose for the screenshots |
| 10:13:06 | **Mitigation started:** `deploy.yml` started by hand with `release=previous` (run 51563177200) |
| 10:13:35 | **Service restored:** `/healthz` answers again, release `9e065d0` |
| 10:14:01 | The rollback run's smoke test passes: health, login, one authenticated call |
| 10:45:08 | #39 merged: the bad commit is reverted |
| 10:49:37 | Release run 51568451741 green. `main` and the server run the same good code again |

The drill script measured the times: "site down" is accurate to about 5 seconds, "site back" to about 2.
The other times come from GitHub.

## Detection
The pipeline noticed by itself, in two independent ways:

1. `deploy.sh` starts the stack with `docker compose up --wait`, which fails when a container does not become
   healthy. The step was red **8 s** after the first failed request.
2. The smoke test then asked the public site from outside and got `HTTP 502` ten times.

The server gave the reason directly:

```
RuntimeError: SUPPORT_EMAIL must be set when APP_ENV is prod
paynudge-api-1         Restarting (1)
paynudge-web-1         Created
paynudge-migrations-1  Exited (0)
```

This worked because someone was watching. Nothing checks the site between two deployments, so a failure at
another moment would not have been noticed by the pipeline.

## Impact
- The whole site, for 143 seconds. `web` waits for a healthy API, so it never started, and Caddy answered 502.
- PostgreSQL, Redis, the worker and the scheduler kept running, so reminders were not affected.
- No data changed: the release had no database migration. After the fix the owner logged in and found the
  invoice and the reminder count unchanged (`p5-site-data-intact.png`).

## Root cause
The API required a setting that the production Compose file did not provide. Five whys:

1. Why was the site down? The API exited at start-up, and the web container waits for it.
2. Why did the API exit? `SUPPORT_EMAIL` was empty with `APP_ENV=prod`, and the code refuses to start then.
3. Why was it empty? The code change added the requirement, but `deploy/prod/docker-compose.yml` was not
   changed with it.
4. Why did CI stay green? The unit tests set the value themselves. CI checks that the production Compose file
   is valid (`make config`), but it **never starts the production stack**. The scanners look for
   vulnerabilities, not for missing settings.
5. Why did one bad release take the whole site down? The deployment replaces the running containers before the
   new ones are known to work. There is one server and no staging environment.

A process that stops on a missing setting is good behaviour: the failure was immediate and named its cause.
The gap is that production was the first place where the release was started with production settings.

## Resolution
1. **Restore service:** rollback to `9e065d0` from the pipeline. `previous` needed no SHA: the failed release
   had never been recorded as healthy, so the script went back to the last one that was
   ([ADR 0025](../adr/0025-rollback-from-recorded-releases.md)).
2. **Fix `main`:** #39 reverts the bad commit. Until it was live, nothing else was merged, because every merge
   deploys `main`. After the revert, `apps/` was identical to the good release, checked with `git diff`.

## Time to recovery
| Measure | Time |
|---|---|
| Outage (site down to site back) | **143 s** (2 min 23 s) |
| Detection (site down to red deploy step) | **8 s** |
| Waiting for a person (red step to rollback started), screenshots included | 106 s |
| Rollback (started to site back) | **29 s** (target: under 5 minutes) |
| Bad change merged to fix live (10:07:24 to 10:49:37) | 42 min 13 s |

Most of the outage was the wait for a person, not the rollback.

## Action items
| Action | Owner | Status |
|---|---|---|
| Revert the bad commit | Owner | Done (#39) |
| Start the production stack in CI before the merge. `make prod-local-up` and `make prod-local-check` already do this locally; the rehearsal on a developer machine showed the same failure | Owner | Open, after the submission |
| Start the new API image once with the production settings in `deploy.sh`, before the running containers are replaced | Owner | Open, after the submission |
| Roll back automatically when the stack does not become healthy, to remove the wait for a person | Owner | Open, to be decided: it must never cross a database migration |
| Watch the public site from outside between deployments, with an alert | Owner | Open, not planned in this project |
| A new required setting goes into `deploy/prod` in the same pull request as the code | Owner | Rule from now on |

## Lessons learned
- **Went well:** the rollback was one command, needed no SHA and no SSH, and took 29 seconds.
- **Went well:** two separate checks failed for the right reason, and the error message named the setting.
- **Went well:** the local rehearsal with the production Compose file predicted the failure (502 on every page).
- **To improve:** green checks prove the code works with the test settings, not with the production ones.
- **To improve:** a failed deployment takes the old release down with it. A check before the switch would have
  made this a red run without an outage.
- **To improve:** in GitHub's deployment list the rollback carries the title of the bad pull request, because it
  shows the commit of `main` that the workflow ran on. The release that is really live is in the job's log.

## Evidence
Files in [`docs/evidence/p5/`](../evidence/p5/).

| What | File |
|---|---|
| The outage in the browser, 3:11 PM local time (10:11 UTC) | `p5-inc002-outage.png` |
| Output of the drill script with all times and the server's message | `p5-inc002-drill-output.png` |
| Red release run: scan and push green, deploy red | `p5-inc002-red-run.png` |
| Log of the red deploy job, both failed steps | `p5-inc002-red-log.png` |
| The rollback run | `p5-deploy-runs-rollback.png` (deploy #3), `p5-run-times.txt` |
| The fix live, data unchanged | `p5-visible-change-live.png`, `p5-site-data-intact.png` |
