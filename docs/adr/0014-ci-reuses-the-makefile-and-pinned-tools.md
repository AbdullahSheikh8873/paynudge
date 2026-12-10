# 0014. CI runs the same Makefile targets, with every tool pinned

- Status: Accepted
- Date: 2026-12-07

## Context
Phase 2 adds GitHub Actions workflows with tests and security gates (spec Section 9). The
repository is public, so workflow logs and artifacts are public too. Phase 1 already runs every
check in containers through the Makefile (`make lint`, `make test`, ADR 0005), so nothing but
Docker and Make is needed on the host. The pipeline has to be explainable line by line in the
viva, and every third-party action is code that runs with access to the repository.

## Options considered
1. **Marketplace actions for each tool** (`setup-python`, `trivy-action`, `gitleaks-action` …)
   — short YAML, but the checks in CI differ from the local ones, and every action is third-party
   code in the supply chain. Popular actions have been compromised through their tags before:
   `tj-actions/changed-files` in March 2025 (GHSA-mw4p-6x4p-x5m5) and the Trivy ecosystem,
   including `trivy-action`, in March 2026 (GHSA-69fq-xp46-6x23). A tag can be moved; a commit
   SHA cannot, which is why every pin is a SHA.
2. **CI calls the Makefile; every tool runs as a container pinned by digest** — the same
   command gives the same result in WSL and on the runner; the only actions are GitHub's own
   (and `docker/*` where a build needs them), each pinned to a full commit SHA.

## Decision
Option 2.

- `pr.yml` (pull requests to `main`) has one job per check, named as in spec Section 9.1, so the
  required status checks keep stable names. Phase 2 PR 1 adds `lint`, `test` and `build`; PR 2
  adds `secrets`, `dockerfile`, `deps` and `iac`; PR 3 adds the image scan and SBOMs to `build`
  (ADR 0015). The jobs run in parallel.
- Each job runs a Makefile target: `make lint` (check-pins, actionlint, ruff, ESLint, tsc),
  `make config` and `make test` (pytest with the 70% gate, web unit tests), `make build` (the
  three runtime images from `deploy/local/docker-compose.yml`, no push), then in the same job
  `make scan-images` and `make sbom` on those images. `make env` creates a throw-away `.env` with
  random values on the runner.
- Trigger `pull_request` only, never `pull_request_target`, so a pull request never runs with
  write access or secrets. No `paths:` filters: a required check that is skipped stays pending.
- Top-level `permissions: contents: read`; a job that needs more asks for it itself
  (from Phase 2 PR 4: `packages: write` on the release push job only).
- `actions/checkout` with `persist-credentials: false`, so the token is not left in `.git/config`
  where a later step (or a scanner's report) could read it.
- `concurrency` per pull request with `cancel-in-progress: true`.
- Runner `ubuntu-24.04` (not `ubuntu-latest`, which moves), a `timeout-minutes` on every job.
- `make check-pins` (`.github/scripts/check-pins.sh`) fails if an action is not pinned to a
  40-character SHA, a workflow has no top-level `permissions:`, or anything grants `write-all`.
  `make lint-workflows` adds actionlint, which also runs shellcheck on every `run:` script.
  Both are part of `make lint`.
- Build caching is not added yet: the run times are measured first (P2-AC-06) and caching is
  added only if the median is above 10 minutes. Measured on 2026-12-10 (Phase 2 PR 7): the median
  of 15 successful pull-request runs is 2 min 05 s, the slowest 5 min 34 s
  (`docs/evidence/p2/pr7-pr-run-times.txt`), so no cache was added.

## Consequences
- A failing check can be reproduced locally with the same `make` command.
- CI builds the test images twice (in `lint` and `test`), because the jobs run on separate
  runners. This costs minutes, not money (Actions is free for public repositories).
- Updating a tool means changing a digest or SHA in one place and in `docs/versions.md`;
  Dependabot (Phase 2 PR 5) proposes these updates.
- The required status checks are configured by hand in the `protect-main` ruleset, in stages
  (`docs/runbooks/github-settings.md`).
