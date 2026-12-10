# INC-001: Vulnerable base image blocked by the image gate (drill)

- Type: deliberate drill (spec Phase 2 task 6), not a production incident
- Date: 2026-12-10 · Severity: none in production (caught on a pull request)
- Pull request: [#17](https://github.com/AbdullahSheikh8873/paynudge/pull/17), branch
  `drill/p2-inc-001-vulnerable-base-image`
- Acceptance criteria: P2-AC-02, P2-AC-07

## Summary
A pull request moved the worker image (`apps/worker/Dockerfile`) to an old base image,
`python:3.12.11-slim-trixie` from August 2025, still pinned by digest. The required `build`
check failed 2 min 37 s after the pull request was opened: the Trivy image scan found 6 CRITICAL
vulnerabilities with a Debian fix in the worker image (OpenSSL and Perl), and the ruleset blocked
the merge. Users saw nothing: no image was built on `main`, nothing was pushed to GHCR and nothing
was deployed. The fix moved the worker back to the current `python:3.12.16-slim-trixie` digest; the
same check was green on the next run.

## Timeline (Asia/Karachi, UTC+5; 2026-12-10)
| Time (PKT) | UTC (12-09) | Event |
|---|---|---|
| 04:21 | 23:21 | Drill branch created from `main` at `417fb04`; candidate base images pulled |
| 04:22–04:47 | 23:22–23:47 | Local check of the candidate. Trivy's database download timed out twice on a slow connection; refreshed once with a longer timeout (drill log) |
| 04:47 | 23:47 | Local `make scan-images` on the worker: 6 CRITICAL with a fix. Candidate chosen |
| 04:48 | 23:48 | Local run of the whole `build` job (three images): only the worker fails the gate |
| 04:52:18 | 23:52:18 | **Change introduced:** commit `d03a051` (the old base image, one Dockerfile) |
| 04:53:24 | 23:53:24 | PR #17 opened; `pr` run 48434702978 starts at 04:53:27 |
| 04:54:42 | 23:54:42 | **Detected:** the step "Trivy image on the three runtime images (fails on CRITICAL with a fix)" of the `build` job prints `trivy image: FAILED for worker` and exits with code 2 |
| 04:56:01 | 23:56:01 | Required check `build` reported red (the SBOM, summary and upload steps run after a failed gate on purpose); the other six checks pass, `secrets` included |
| 04:56–05:13 | 23:56–00:13 | Held on purpose: the owner takes the red screenshots |
| 05:13 | 00:13 | **Mitigation started:** confirmed that `python:3.12-slim-trixie` still resolves to the `3.12.16-slim-trixie` digest; worker Dockerfile moved back |
| 05:14–05:19 | 00:14–00:19 | Local `make lint`, `make test`, `make build`, `make scan-images` pass; 0 CRITICAL in api, worker and web |
| 05:19:53 | 00:19:53 | Fix committed as `0ddba99`, pushed at 05:20:34 |
| 05:20:38 | 00:20:38 | `pr` run 48438862884 starts |
| 05:21:35 | 00:21:35 | The same Trivy step prints `trivy image: no CRITICAL vulnerability with a fix available in api worker web` |
| 05:22:36 | 00:22:36 | **Restored:** all seven checks green on PR #17 (run 1 min 58 s) |

## Detection
The `build` job of `pr.yml` builds the three runtime images and runs `make scan-images` (Trivy
0.77.0, `--severity CRITICAL --ignore-unfixed --exit-code 1` on each saved image tar, ADR 0015).
`build` is a required check, so the red result blocked the merge. From opening the pull request
(04:53:24) to the gate's failure: **1 min 18 s**; the scan step itself ran 34 s (04:54:08 to
04:54:42). To the red check on the pull request: **2 min 37 s** (04:56:01), because the SBOM,
summary and upload steps still run after a failed gate so the reports can be compared.

What the log showed:

```
/images/api.tar (debian 13.8)       Total: 56 (HIGH: 56, CRITICAL: 0)
/images/worker.tar (debian 13.1)    Total: 131 (HIGH: 125, CRITICAL: 6)
/images/web.tar (debian 13.8)       Total: 53 (HIGH: 53, CRITICAL: 0)
trivy image: FAILED for worker, a CRITICAL vulnerability with a fix is listed above
##[error]Process completed with exit code 2.
```

The six findings, all with status `fixed` in Debian 13:

| Package | Vulnerability | Installed | Fixed in |
|---|---|---|---|
| `libssl3t64` | CVE-2026-31789 | 3.5.1-1 | 3.5.5-1~deb13u2 |
| `openssl` | CVE-2026-31789 | 3.5.1-1 | 3.5.5-1~deb13u2 |
| `openssl-provider-legacy` | CVE-2026-31789 | 3.5.1-1 | 3.5.5-1~deb13u2 |
| `perl-base` | CVE-2026-13221 | 5.40.1-6 | 5.40.1-6+deb13u1 |
| `perl-base` | CVE-2026-42496 | 5.40.1-6 | 5.40.1-6+deb13u1 |
| `perl-base` | CVE-2026-8376 | 5.40.1-6 | 5.40.1-6+deb13u1 |

The other gates passed on the same commit, as intended: `check-pins` (the image is pinned by
digest), Hadolint, Trivy config. Grype (report only) also ran on the SBOMs; it does not decide.

## Impact
None outside the pull request. The vulnerable image existed only on the GitHub runner and on the
developer's machine. `release.yml` runs only on pushes to `main`, so no image of the red commit was
pushed to GHCR. The red commit stays in the branch history (linear history, rebase merge), but
the release after the merge builds the fixed tree.

## Root cause
The drill introduced it on purpose. The question is how such a change could happen for real.
Five whys:

1. Why was the worker image vulnerable? Its base image was `python:3.12.11-slim-trixie` with
   Debian packages from August 2025 (OpenSSL 3.5.1, Perl 5.40.1-6).
2. Why were the packages old? A digest pin freezes every package in the base image. That is the
   point of the pin (reproducible builds), but the image never gets Debian's security fixes
   until the digest moves.
3. Why would the digest not move? In practice: a tag copied from an old tutorial or branch, a
   revert, or a pin nobody updated. Nothing in the Dockerfile shows its age.
4. Why did the other checks not notice? `check-pins` and Hadolint check *how* the image is
   pinned, not *what* is in it, and Trivy `fs` reads lock files, not base images.
5. Why was it caught at all? Because the pull-request pipeline also scans the built images
   (plan gap G1, ADR 0015). The spec put the image scan in the release workflow only; without
   G1 this would have been found only after the merge, on `main`.

## Resolution
`apps/worker/Dockerfile`, `build` and `runtime` stages, back to
`python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`:
the image the api already uses and the one `python:3.12-slim-trixie` points to on 2026-12-10
(image created 2026-11-24). Same Python minor and Debian release, so no code or dependency
change. No `.trivyignore.yaml` entry was added. The `build` job of the next run (48438862884,
commit `0ddba99`) showed:

```
/images/api.tar (debian 13.8)       Total: 56 (HIGH: 56, CRITICAL: 0)
/images/worker.tar (debian 13.8)    Total: 56 (HIGH: 56, CRITICAL: 0)
/images/web.tar (debian 13.8)       Total: 53 (HIGH: 53, CRITICAL: 0)
trivy image: no CRITICAL vulnerability with a fix available in api worker web
```

The HIGH findings are reported, not blocking (ADR 0015); they are the same as on `main`.

## Time to recovery
- From detection (gate failed, 04:54:42) to the green check (05:22:36): **27 min 54 s**, of which
  about 17 minutes (04:56 to 05:13) were a deliberate hold for the red screenshots.
- Hands-on fix, from mitigation start (05:13) to the green check: **about 10 minutes**: 5 min of
  local checks, under a minute to commit and push, 1 min 58 s of CI.

## Action items
| Action | Owner | Status |
|---|---|---|
| Image scan on every pull request, as a required check (`build`) | — | Done (PR 3, ADR 0015) |
| The release scans every image again before it pushes (`release.yml`, `needs: scan`) | — | Done (PR 4, ADR 0016) |
| Weekly Dependabot `docker` updates for the three Dockerfiles, api and worker in one PR (a 3.12 patch tag is proposed; minor and major are held back) | — | Done (PR 5, ADR 0017) |
| A rebuilt image under an unchanged tag is not proposed by Dependabot: move the digest by hand when Trivy reports a fixed HIGH or CRITICAL in a base package (ADR 0017) | Owner | Open, manual |
| Base images on `main` still have 53–56 HIGH findings, some with a Debian fix; move the digests when a newer image is published | Owner | Open |
| Demonstrate the release red path (a failing scan on `main` stops the push) | — | Not planned; covered by the workflow and the local simulation (ADR 0016) |

## Lessons learned
- **Went well:** the gate failed for the right reason only. One required check went red, the log
  named the image, the packages and the fixed versions, and the fix was a two-line change. The
  local `make build scan-images` gave the same numbers as CI, so the result could be predicted
  before pushing.
- **Went well:** scanning all three images before the gate decides showed at once that api and web
  were clean, so the cause was clearly the worker change.
- **To improve:** on a slow connection the local Trivy database download (about 80 MB) exceeds
  Trivy's default 5-minute timeout. CI was not affected (the `build` job restores the database
  from the cache that the `deps` job saves).
- **To improve:** pinning by digest is only safe together with something that moves the digest.
  Dependabot covers new tags, not rebuilds under the same tag.

## Evidence
Files in [`docs/evidence/p2/`](../evidence/p2/); the screenshots were taken by the owner.

| Criterion | Evidence | Result |
|---|---|---|
| P2-AC-02: a PR with a vulnerable base image is blocked by Trivy | `pr6b-red-checks.png` (1 failing, 6 successful; `build` required and failing), `pr6b-red-trivy-log.png` (worker `CRITICAL: 6`), `pr6b-red-trivy-log-2.png` (`trivy image: FAILED for worker`, exit code 2), `pr6b-ci-red-trivy-step.txt` (run 48434702978), `pr6b-local-red-gate.txt`, `pr6b-drill-log.md` | **Pass**: required check `build` red on `d03a051`, merge blocked |
| P2-AC-02: the patched version passes | `pr6b-green-checks.png` (7 successful checks, Rebase and merge enabled), `pr6b-green-pr-list.png` (PR #17, 7/7), `pr6b-make-lint-test-build.txt`; runs 48438862884 (`0ddba99`) and 48440168642 (head `fb62e5e`, the run the screenshots show) | **Pass**: all seven checks green from `0ddba99` on |
| P2-AC-07: this report, with red and green screenshots | This file; the five screenshots above | **Pass** |

Exact commands, digests and times: [pr6b-drill-log.md](../evidence/p2/pr6b-drill-log.md).
