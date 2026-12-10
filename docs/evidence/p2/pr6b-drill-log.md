# Phase 2 PR 6b: INC-001 drill log

Drill for P2-AC-02 and P2-AC-07, pull request
[#17](https://github.com/AbdullahSheikh8873/paynudge/pull/17), branch
`drill/p2-inc-001-vulnerable-base-image`, from `main` at `417fb04`. Report:
[INC-001](../../incidents/INC-001-vulnerable-base-image.md). All times 2026-12-10, Asia/Karachi
(UTC+5). Local machine: WSL Ubuntu 24.04, Docker 29.1.3, Trivy 0.77.0 (pinned in the `Makefile`).
Home directory paths are written as `~`.

## Images

| Role | Image | Index digest | Image created |
|---|---|---|---|
| Before and after (main, api) | `python:3.12.16-slim-trixie` | `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` | 2026-11-24 |
| Drill (commit 1 only) | `python:3.12.11-slim-trixie` | `sha256:47ae396f09c1303b8653019811a8498470603d7ffefc29cb07c88f1f8cb3d19f` | 2025-08-08 |
| Not used (fallback candidate, PR 3's local gate test) | `python:3.12.0-slim-bookworm` | `sha256:19a6235339a74eca01227b03629f63b6f5020abc21142436eced6ec3a9839a76` | 2023-10-21 |

The digests are the `RepoDigests` of the pulled tags (the multi-platform index, as in
`docs/versions.md`). The trixie 3.12.11 tag was tried first because it differs from the current pin
only in age (same Python minor, same Debian release); it failed the gate, so the bookworm fallback
was not needed.

## Commands and times

| PKT | Command | Result |
|---|---|---|
| 04:21 | `git switch -c drill/p2-inc-001-vulnerable-base-image` (at `417fb04`) | branch created |
| 04:21 | `docker pull python:<tag>` and `docker image inspect python:<tag> --format '{{json .RepoDigests}} created={{.Created}}'` for the three tags above | digests in the table above |
| 04:22 | In `apps/worker/Dockerfile`, both `FROM python:…` lines (stages `build` and `runtime`) set to the drill image | 2 lines changed |
| 04:22, 04:28 | `make build IMAGE_NAMES=worker` then `make scan-images IMAGE_NAMES=worker` | build passed; `make trivy-db` failed twice: `failed to download artifact from mirror.gcr.io/aquasec/trivy-db:2 … context deadline exceeded` (local connection about 300 KB/s) |
| 04:34–04:47 | The `make trivy-db` command with one extra flag, `--timeout 20m` (the Makefile was not changed): `docker run --rm --user "$(id -u):$(id -g)" --env HOME=/tmp --volume ~/.cache/trivy:/cache aquasec/trivy:0.77.0@sha256:6c905f47… image --cache-dir /cache --disable-telemetry --skip-version-check --download-db-only --timeout 20m --quiet` | database `UpdatedAt` 2026-12-09T19:19:53Z; later `make` runs found it fresh and did not download again |
| 04:47 | `make build IMAGE_NAMES=worker` then `make scan-images IMAGE_NAMES=worker` | worker: `Total: 131 (HIGH: 125, CRITICAL: 6)`, `trivy image: FAILED for worker` |
| 04:48 | `jq` on `reports/trivy-image-worker.json`: every CRITICAL with package, CVE, installed and fixed version | six rows, all `fixed` (INC-001, Detection) |
| 04:48 | `make build` then `make scan-images` (all three images, as the CI `build` job) | api 0 CRITICAL, worker 6, web 0; `FAILED for worker` only. Output: `pr6b-local-red-gate.txt` |
| 04:49–04:52 | `make check-pins scan-dockerfiles scan-config` | all pass: only the image scan should fail |
| 04:52:18 | `git commit` (Dockerfile only) | `d03a051` `test(worker): INC-001 drill, pin an old base image the image gate must block` |
| 04:53:24 | `git push -u origin drill/p2-inc-001-vulnerable-base-image`, `gh pr create` | PR #17 |
| 04:53:27 | GitHub `pr` run 48434702978 (event `pull_request`) | started |
| 04:54:42 | Step 7 of `build`, "Trivy image on the three runtime images (fails on CRITICAL with a fix)" | `trivy image: FAILED for worker …`, exit code 2. Excerpt: `pr6b-ci-red-trivy-step.txt` |
| 04:56:01 | Run finished | `build` failure; `lint`, `test`, `secrets`, `dockerfile`, `deps`, `iac` success |
| 04:57 | `gh pr checks 17`; `gh run view 48434702978 --log-failed` | as above |
| (owner) | Red screenshots `pr6b-red-checks.png`, `pr6b-red-trivy-log.png`, `pr6b-red-trivy-log-2.png` | owner confirmed "red screenshots done" |
| 05:13 | `docker pull python:3.12-slim-trixie`; `docker image inspect` | resolves to `sha256:5b5fe805…`, `PYTHON_VERSION=3.12.16`: still the current image |
| 05:13 | Both `FROM python:…` lines of `apps/worker/Dockerfile` back to `3.12.16-slim-trixie@sha256:5b5fe805…` | the file equals `main` again |
| 05:14–05:19 | `make lint`, `make test`, `make down`, `make build`, `make scan-images` | all exit 0: check-pins and actionlint OK, ruff and ESLint/tsc clean, 288 tests passed, coverage 99.78%, web unit tests passed, `trivy image: no CRITICAL vulnerability with a fix available in api worker web`. Output: `pr6b-make-lint-test-build.txt` |
| 05:19:53 | `git commit` (Dockerfile only) | `0ddba99` `fix(worker): move the base image back to python 3.12.16-slim-trixie (INC-001)` |
| 05:20:34 | `git push` | branch updated |
| 05:20:38–05:22:36 | GitHub `pr` run 48438862884 | all seven checks pass (`build` 1 min 53 s; its Trivy step at 05:21:35: worker `debian 13.8`, `Total: 56 (HIGH: 56, CRITICAL: 0)`) |
| 05:23 | `gh pr checks 17`; `gh run view 48438862884 --job <build job> --log` | as above |
| 05:29–05:31 | GitHub `pr` run 48440168642 on the docs commits (head `fb62e5e`) | all seven checks pass |
| (owner) | Green screenshots `pr6b-green-checks.png`, `pr6b-green-pr-list.png` | taken on the head commit `fb62e5e` (run 48440168642): 7 of 7 checks passed |

## The first green `secrets` check on a pull request
Run 48434702978 is the first `pr` run where `secrets` passed on a pull request since the Gitleaks
drill (PR 6a, #16) was closed and its branch deleted: `secrets success` in 7 s (04:53:31 to
04:53:38). While the drill branch existed, the full-history scan failed on every pull request
(ADR 0015, Consequences).

## Files
| File | What it is |
|---|---|
| `pr6b-local-red-gate.txt` | Local `make build` and `make scan-images` on the drill commit's tree (three images); `docker run` command lines left out |
| `pr6b-ci-red-trivy-step.txt` | The Trivy step of the red CI run (job `build`, run 48434702978), `docker pull` progress lines left out |
| `pr6b-make-lint-test-build.txt` | Local `make lint`, `make test`, `make build`, `make scan-images` after the fix |
| `pr6b-red-checks.png` | Owner's screenshot: PR #17 on `d03a051`, "1 failing, 6 successful checks", the required `pr / build (pull_request)` failing, merge blocked |
| `pr6b-red-trivy-log.png` | Owner's screenshot: the Trivy step of the red `build` job, `/images/worker.tar (debian 13.1)`, `Total: 131 (HIGH: 125, CRITICAL: 6)` |
| `pr6b-red-trivy-log-2.png` | Owner's screenshot: the end of the same step, `trivy image: FAILED for worker, …`, `Error: Process completed with exit code 2`, and the SBOM, summary and upload steps that still ran after it |
| `pr6b-green-checks.png` | Owner's screenshot: PR #17 after the fix, "All checks have passed, 7 successful checks", no conflicts, **Rebase and merge** enabled |
| `pr6b-green-pr-list.png` | Owner's screenshot: the open pull request list, PR #17 with 7/7 checks passed |
