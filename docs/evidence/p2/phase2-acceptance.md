# Phase 2 acceptance — CI and DevSecOps, criteria with the proof

Checked on 2026-12-10 on branch `docs/p2-evidence-acceptance` (Phase 2 PR 7), on top of `main` at
`4571aa0` with Phase 2 PRs 1 to 5 (#11 to #15) and 6b (#17) merged; the Gitleaks drill PR 6a (#16)
was closed without merging. "Pass" means an evidence file for it is in the repository. Files named
below are in `docs/evidence/p2/` unless a path is given. Run IDs are GitHub Actions runs of this
repository (`https://github.com/AbdullahSheikh8873/paynudge/actions/runs/<id>`).

## Acceptance criteria (spec Section 6, Phase 2)

| ID | Criterion | Result | Evidence (files and runs) |
|---|---|---|---|
| P2-AC-01 | A pull request containing a fake AWS key is blocked by Gitleaks | **Pass** | PR #16, branch `drill/p2-gitleaks`, commit `33f1c74`; `pr` run **48423321003**: required check `secrets` failed in 18 s on both Gitleaks steps (PR commits: 1 commit, 1 leak; full history: 151 commits, 1 leak, `aws-access-token`, secret `REDACTED`), merge blocked. `p2-gitleaks-drill-log.md` (steps and results), `p2-gitleaks-drill-pre-commit-blocked.txt` (the pre-commit hook blocked the commit first), `p2-gitleaks-drill-commit-skip.txt` (the one commit made with `SKIP=gitleaks`), `p2-gitleaks-drill-make-scan-secrets.txt` (`make scan-secrets` exit non-zero, 1 leak), screenshots `pr6a-drill-checks.png` (1 failing, 6 successful, Rebase and merge greyed out), `pr6a-drill-secrets-log.png` (`Secret: REDACTED`, `RuleID: aws-access-token`), `pr6a-drill-secrets-log-2.png` (`leaks found: 1`, exit code 2). Back to green: the next `pr` run, **48434702978** (PR #17), passed `secrets` in 7 s |
| P2-AC-02 | A pull request with a vulnerable base image is blocked by Trivy; the patched version passes | **Pass** | PR #17, report [`INC-001`](../../incidents/INC-001-vulnerable-base-image.md). Red: `pr` run **48434702978** on `d03a051` (worker on `python:3.12.11-slim-trixie`): required check `build` failed, Trivy `Total: 131 (HIGH: 125, CRITICAL: 6)`, `trivy image: FAILED for worker`, exit code 2; `pr6b-ci-red-trivy-step.txt`, `pr6b-local-red-gate.txt`, `pr6b-red-checks.png`, `pr6b-red-trivy-log.png`, `pr6b-red-trivy-log-2.png`. Green: runs **48438862884** on `0ddba99` (worker back on `3.12.16-slim-trixie`, `CRITICAL: 0`) and **48440168642** on `fb62e5e`, all seven checks; `pr6b-make-lint-test-build.txt`, `pr6b-green-checks.png`, `pr6b-green-pr-list.png`; `pr6b-drill-log.md` |
| P2-AC-03 | Every release run uploads three SBOM artifacts, one per image | **Pass** (runs #1 to #3) | `pr7-release-checks.txt` (made by `pr7-release-checks.sh`): release runs **48215686454** (#1, `8afecbe`), **48420383356** (#2, `417fb04`) and **48603838141** (#3, `4571aa0`) each have exactly `sbom-paynudge-api`, `sbom-paynudge-worker` and `sbom-paynudge-web`; `pr4-release-run-artifacts.png` (run #1's artifact list); `pr6b-release-runs.png` (runs #1 to #3 green); `pr4-release-evidence.md` |
| P2-AC-04 | Every third-party action is pinned to a commit SHA, and no workflow grants write-all permissions | **Pass** | `pr7-make-lint-test-build.txt` (`make check-pins` and `make lint` on this branch: every action in `pr.yml` and `release.yml` pinned to a 40-character SHA, top-level `permissions` set, no `write-all`; actionlint OK); `pr1-workflow-policy-checks.txt` (the check fails on a tag, a branch, a missing `permissions:` and `write-all`); `pr4-workflow-checks.txt` (`release.yml`: `packages: write` on the `push` job only); `pr5-dependabot-checks.txt` (a Dependabot-style `uses:` line passes, a tag-only line fails). The `lint` job runs the same check on every pull request, for example run **48601568103** |
| P2-AC-05 | Images are tagged with the git SHA; no `latest` tag is pushed | **Pass** (runs #1 to #3) | `pr7-release-checks.txt`: the anonymous GHCR tag lists of `paynudge-api`, `paynudge-worker` and `paynudge-web` hold exactly the three full commit SHAs of release runs #1 to #3 and no `latest`; `pr4-ghcr-tags.txt` (state after run #1), `pr4-ghcr-paynudge-api.png`, `pr4-ghcr-paynudge-worker.png`, `pr4-ghcr-paynudge-web.png` (public packages, one SHA tag); `pr4-tag-dry-run.txt` (`push-image.sh` refuses `latest`, a short SHA and `v1.0.0`) |
| P2-AC-06 | Median pull-request pipeline duration is measured and recorded (target under 10 minutes) | **Pass** | `pr7-pr-run-times.txt` (made by `pr7-pr-run-times.sh`, median computed in Python from the raw `gh` output): **median 2 min 05 s** over 15 completed, successful `pull_request` runs of `pr.yml` (#1 to #8, #10 to #12, #15 to #18), min 1 min 30 s, max 5 min 34 s (run 48601568103); 2 min 17 s over the 11 runs with the image scan (#5 onwards). Excluded: #9 (48406876228, cancelled by a newer push), #13 (48423321003) and #14 (48434702978), both red on purpose for P2-AC-01 and P2-AC-02 |
| P2-AC-07 | `docs/incidents/INC-001-...md` is complete, with red and green screenshots | **Pass** | [`docs/incidents/INC-001-vulnerable-base-image.md`](../../incidents/INC-001-vulnerable-base-image.md): every section of the spec's template (Section 12.2: summary, timeline, detection, root cause, resolution, time to recovery, action items, lessons learned), with the red screenshots `pr6b-red-checks.png`, `pr6b-red-trivy-log.png`, `pr6b-red-trivy-log-2.png` and the green `pr6b-green-checks.png`, `pr6b-green-pr-list.png` |

## Spec "Evidence to capture"

| Spec item | Where |
|---|---|
| Red run | `pr6b-red-checks.png`, `pr6b-red-trivy-log.png`, `pr6b-red-trivy-log-2.png` (run 48434702978); `pr6a-drill-checks.png` (run 48423321003) |
| Green run | `pr6b-green-checks.png`, `pr6b-green-pr-list.png` (run 48440168642); `pr6b-release-runs.png` (release runs #1 to #3) |
| Gitleaks failure | `pr6a-drill-secrets-log.png`, `pr6a-drill-secrets-log-2.png`, `p2-gitleaks-drill-*.txt` |
| SBOM artifact | `pr4-release-run-artifacts.png`, `pr7-release-checks.txt` |
| Duration table | `pr7-pr-run-times.txt` |

Other Phase 2 screenshots: `actions-settings.png`, `ruleset-step1.png`, `ruleset-step2.png`
(runbook steps 1 and 2), `pr5-dependabot-settings.png` and `pr5-dependabot-jobs.png` (the five
Dependabot update jobs ran green on `main`).

## Phase 2 tasks (spec Section 6) at a glance

| Task | Result | Where |
|---|---|---|
| 1. `pr.yml`: ruff and ESLint, pytest with coverage, Gitleaks on the diff and full history, Hadolint, Trivy fs and config, `docker build` of the three images | Done, plus a Trivy image scan and SBOMs in `build` (gap G1, needed for P2-AC-02) | PRs 1 to 3 (#11 to #13), ADRs 0014 and 0015 |
| 2. `release.yml`: full-SHA tags, Trivy image gate, Syft SBOM artifacts, Grype, push to GHCR | Done, **without the GitHub Actions layer cache** (see "Known gaps") | PR 4 (#14), ADR 0016 |
| 3. Hardening: `contents: read` at the top, SHA pins, `concurrency` | Done (release concurrency does not cancel a running release, ADR 0016) | `make check-pins`, P2-AC-04 |
| 4. Dependabot or Renovate | Done, Dependabot | PR 5 (#15), ADR 0017 |
| 5. Status badge | Done, `pr` and `release` badges | `README.md` |
| 6. INC-001 drill | Done | PR 6b (#17), P2-AC-02 and P2-AC-07 |

## Known gaps (honest list)

- **Not covered by Dependabot, updated by hand:** the six scanner images pinned in `Makefile`
  variables (`ACTIONLINT_IMAGE`, `GITLEAKS_IMAGE`, `TRIVY_IMAGE`, `HADOLINT_IMAGE`, `SYFT_IMAGE`,
  `GRYPE_IMAGE`), the three pre-commit hook revisions in `.pre-commit-config.yaml`, and a new
  digest published under an unchanged tag (Dependabot moves a digest only together with its tag).
  ADR 0017, "Not covered".
- **HIGH findings in the base images:** 0 CRITICAL, but 51 to 56 HIGH per image, all in Debian 13.8
  base packages: api 54, worker 54, web 51 on 2026-12-09 (ADR 0015), and 56, 56, 53 on 2026-12-10
  (`pr6b-make-lint-test-build.txt`). They are report-only by design (the gate is CRITICAL with a
  fix) and were not fixed in this phase.
- **No Dependabot pull request has been opened yet.** All 17 pull requests of the repository are
  the owner's (`gh pr list --state all --author app/dependabot` returns none, 2026-12-10). The five
  update jobs ran green (`pr5-dependabot-jobs.png`), so the configuration is read, but the path
  "Dependabot pull request → seven checks → Rebase and merge" (runbook) has not been exercised.
- **The drill commit stays on GitHub.** Commit `33f1c74` with the fake key is still reachable
  through `refs/pull/16/head` of the closed PR #16; GitHub does not delete pull-request refs. The
  key is fake (issued by no one, belongs to no AWS account), so there was nothing to revoke. A real
  key would have been revoked and rotated first (ADR 0015, "A real secret"). The full-history scan
  does not fetch `refs/pull/*`, so it is green again (`p2-gitleaks-drill-log.md`).
- **The release red path is not demonstrated.** Release runs #1 to #3 were green, so no run has
  shown a failing scan stopping the push; that rests on the workflow (`push` needs all three
  scans) and the local simulation (`pr4-release-simulation.txt`). The INC-001 drill showed the same
  gate failing on a pull request only.
- **No GitHub Actions layer cache in `release.yml`** (spec task 2). It was deferred until the
  timings were measured (ADR 0016, option 5; ADR 0014). With a 2 min 05 s median pull-request run
  and release runs of 2 min 41 s to 2 min 50 s (`pr7-release-checks.txt`), it was not added.
- **Docker Compose files are not scanned** by Trivy config (no Compose scanner); the owner chose to
  rely on review and `docker compose config` (ADR 0015, "Not covered").
- **No separate Phase 2 plan document.** The plan (gaps G1 to G6, decisions D1 to D15) was agreed
  in the chat and is summarised in `docs/AI-USAGE.md` (entry "Phase 2 plan and PR 1"), as for
  Phase 1; the spec itself is `docs/PROJECT_SPEC.md`, Section 6.
