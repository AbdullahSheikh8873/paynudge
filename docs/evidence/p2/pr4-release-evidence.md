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

## After the first release run (owner)

| Criterion | File | Status |
|---|---|---|
| P2-AC-03: three SBOM artifacts in one release run | `release-run-sbom-artifacts.png`: the run page, **Artifacts** section with `sbom-paynudge-api`, `sbom-paynudge-worker`, `sbom-paynudge-web` | _TODO (owner): add after the first release run_ |
| P2-AC-05: only the SHA tag, no `latest` | `ghcr-tags.txt`: output of the `gh api` loop in runbook step 3, plus the `git rev-parse origin/main` it should match | _TODO (owner)_ |
| P2-AC-05 and D11: packages public and linked | `ghcr-paynudge-api.png`, `ghcr-paynudge-worker.png`, `ghcr-paynudge-web.png` | _TODO (owner)_ |
| Release run link and duration | Run URL and the time from start to finish of the run: _TODO (owner)_ | _TODO (owner)_ |
