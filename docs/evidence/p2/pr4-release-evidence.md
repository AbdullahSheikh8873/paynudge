# Phase 2 PR 4 — release workflow evidence

`release.yml` runs only after a merge to `main`, so the pull request cannot show it working.
The files below are split into what was checked before the merge (in this folder now) and what
the owner adds after the first release run
([runbook step 3](../../runbooks/github-settings.md#step-3--after-phase-2-pr-4-is-merged-and-the-first-release-run-is-green)).

## Before the merge (local, WSL)

| File | Shows |
|---|---|
| `pr4-workflow-checks.txt` | `make check-pins` (2 workflows) and actionlint with shellcheck pass on `release.yml`; shellcheck passes on the four scripts; `IMAGE_TAG` reaches the three image names in Compose |
| `pr4-tag-dry-run.txt` | The tag rule in `push-image.sh`: the full commit SHA is accepted (owner lower-cased); `latest`, a short SHA, an upper-case SHA, `v1.0.0`, a suffixed SHA, an unknown image and an invalid owner are refused |
| `pr4-release-simulation.sh` | The script that simulates both jobs locally |
| `pr4-release-simulation.txt` | Its output: per image, `make build`, `make scan-images` and `make sbom` with the full SHA; then, with the built image removed, the push from the tar to a registry on 127.0.0.1, the image ID check and the read-back of the configuration digest; the registry holds one SHA tag per image; a tar with the wrong image ID is refused |
| `pr4-make-lint-test-build.txt` | `make lint`, `make test`, `make config`, the pull-request `build` path with the default `local` tag, and Gitleaks on the full history |

## After the first release run (owner, recorded in Phase 2 PR 5)

Release run #1, triggered by the merge of PR 4: commit
8afecbe8cb457ba4d735c64f2f6302d1e12fdb4b (written `8afecbe` or `<SHA>` below).
<https://github.com/AbdullahSheikh8873/paynudge/actions/runs/48215686454>, event `push`,
conclusion **success**, 2026-12-09 02:45:59 to 02:48:40 UTC: **2 min 41 s**. Six jobs green
(`scan (api)`, `scan (worker)`, `scan (web)`, `push (api)`, `push (worker)`, `push (web)`), nine
artifacts.

| Criterion | File | Status |
|---|---|---|
| P2-AC-03: three SBOM artifacts in one release run | `pr4-release-run-artifacts.png`: the run's six green jobs and its **Artifacts**: `sbom-paynudge-api` (333 KB), `sbom-paynudge-worker` (333 KB), `sbom-paynudge-web` (294 KB), plus `reports-release-*` ×3 and `image-paynudge-*` ×3 | **Pass** for run #1 |
| P2-AC-05: only the SHA tag, no `latest` | `pr4-ghcr-tags.txt` (made by `pr4-ghcr-tags.sh`): the registry's tag list of each package, read anonymously; each holds exactly one tag, `<SHA>`, equal to `git rev-parse origin/main` printed below it | **Pass** for run #1 |
| P2-AC-05 and D11: packages public and linked | `pr4-ghcr-paynudge-api.png`, `pr4-ghcr-paynudge-worker.png`, `pr4-ghcr-paynudge-web.png`: each page shows **Public**, the repository `paynudge`, and one tagged version, `<SHA>`. The anonymous read in `pr4-ghcr-tags.txt` (no login) also shows they are public | **Pass** |
| Release run link and duration | Above: run #1, 2 min 41 s | Recorded |

The package pages also show a grey **Latest** badge. That is GitHub's label for the newest version
of a package, not an image tag: the registry's tag list has no `latest`.

### What this run does not show
- **The red path is not demonstrated on `main`.** Run #1 passed every gate, so it shows that a
  green scan leads to a push; it does not show that a red scan stops the push. That rests on the
  workflow (`push` has `needs: scan`, and the tar is uploaded only after the gate and the SBOM
  passed) and on the local simulation (`pr4-release-simulation.txt`). The pull-request side of the
  red path (a vulnerable base image blocked) is shown by INC-001 in Phase 2 PR 6; that drill
  never reaches `main`, so the release red path stays undemonstrated unless a real finding causes
  it.
- The digests the push step compared are in the `push` job summaries of the run, not copied here.
- Every later merge to `main` publishes three more images under that commit's SHA, so the tag
  lists will grow; `pr4-ghcr-tags.txt` is the state right after run #1 (read before any other
  merge).
