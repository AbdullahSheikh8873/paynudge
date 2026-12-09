# 0017. Dependency updates with Dependabot

- Status: Accepted (the configuration is checked by GitHub only after the merge)
- Date: 2026-12-10 (Phase 2 PR 5)

## Context
Spec Phase 2 task 4: "Enable Dependabot or Renovate for Python, npm, Docker and GitHub Actions"
(a SHOULD item, plan decision D13). Every version in the repository is pinned exactly (CLAUDE.md
rule 5): Python and npm through lock files, base images by digest, actions by commit SHA. Pins
make builds repeatable but go stale. ADR 0015 already found that the Debian base images have
HIGH findings with a fix, so the digests are due for an update, and a newly published CVE can turn
an unrelated pull request red.

What has to be updated, found by listing every manifest in the repository
(`docs/evidence/p2/pr5-dependabot-checks.txt`):

| Ecosystem | Where | Notes |
|---|---|---|
| uv | `apps/api` (`pyproject.toml`, `uv.lock`) | The only Python project. The worker image is built from it; `apps/worker` has only a Dockerfile. |
| npm | `apps/web` (`package.json`, `package-lock.json`) | |
| Docker | `apps/api`, `apps/worker`, `apps/web` Dockerfiles | `python`, `node`, `ghcr.io/astral-sh/uv`, each `tag@sha256:digest` |
| Docker Compose | `deploy/local/docker-compose.yml` | `postgres`, `redis`, `axllent/mailpit`; the `paynudge-*` images are built, not pulled. `deploy/prod` is empty until Phase 5. |
| GitHub Actions | `.github/workflows/pr.yml`, `release.yml` | `uses: owner/action@<sha>  # vX.Y.Z` |
| Not covered | the six scanner images in the `Makefile` (`*_IMAGE := name:tag@sha256:...`), `.pre-commit-config.yaml` | Dependabot does not read Makefiles; the pre-commit hooks are outside the spec's list |

## Options considered
1. **Renovate** — more flexible (it can read the Makefile with a regex manager, and refresh a
   digest under an unchanged tag), but it is a third-party GitHub App with write access to the
   repository, and its configuration is larger to explain.
2. **Dependabot, one pull request per dependency** (the default) — built into GitHub, no app to
   install; but about 30 pinned items would mean many small pull requests, and each merge
   publishes three images (ADR 0016).
3. **Dependabot, one grouped pull request per ecosystem for minor and patch updates, majors on
   their own** — few pull requests, and a major version (which may need code changes) is reviewed
   and refused separately without blocking the routine updates.

## Decision
Option 3, in `.github/dependabot.yml`:

- Five entries: `uv` (`/apps/api`), `npm` (`/apps/web`), `docker` (`/apps/api`, `/apps/worker`,
  `/apps/web` in one entry, so api and worker get the same `python` digest in the same pull
  request), `docker-compose` (`/deploy/local`), `github-actions` (`/`).
- Weekly, Monday 06:00 UTC. One group per ecosystem (`patterns: ["*"]`, minor and patch);
  a major update gets its own pull request. At most 2 open version-update pull requests per
  entry.
- **Cooldown of 7 days**: a release is proposed only once it is a week old. Compromised releases
  are usually found and pulled within days (`tj-actions/changed-files`, the Trivy releases,
  ADR 0014). Security updates are not delayed by the cooldown.
- Labels `dependencies` plus `python`, `javascript`, `docker` or `github-actions`. Dependabot does
  not create custom labels, so the owner creates them once (runbook step 4).
- Commit messages follow our Conventional Commits: `chore(deps): ...` and `chore(deps-dev): ...`
  for packages and images, `ci(deps): ...` for actions.
- Actions keep their format: Dependabot replaces the SHA and the version in the comment together,
  so `make check-pins` still passes (shown with a Dependabot-style line in the PR 5 evidence).

### Held back on purpose (`ignore` rules)
| Item | Rule | Why |
|---|---|---|
| `python` image | patch only | The stack is Python 3.12 (`requires-python = "==3.12.*"`, ruff `py312`). |
| `node` image, `@types/node` | no major | Node.js stays on the 26 LTS line (`engines.node` in `package.json`). |
| `postgres` image | no major | A new major cannot open the old data directory; it needs a dump and restore. |
| `ghcr.io/astral-sh/uv` image, `uv_build` | ignored | They must move together with `tool.uv.required-version = "==0.13.12"` and the local `pipx` install. An image bump alone would make `uv sync` refuse to run. Updated by hand in one pull request. |
| `typescript` `>=6.1.0`, `eslint` `>=10` | ignored | `eslint-config-next` 16.5.0 supports neither (`docs/versions.md`). Remove the rules when it does. |

### How a Dependabot pull request goes through the pipeline
Dependabot pushes a branch in this repository and opens a pull request to `main`. `pr.yml` runs
on `pull_request`, with a read-only token and no secrets (it uses none), so it behaves exactly as
for any other pull request; the seven required checks must pass; the ruleset allows only rebase
merging and there is no bypass, so nothing is merged automatically. The owner reviews and merges
by hand. The merge runs `release.yml` and publishes three new images.

## Consequences
- **Checked only by GitHub, after the merge:** the file's schema (unknown keys, an ecosystem's
  support for `cooldown` or `directories` with groups), whether each ecosystem's update job runs,
  and what the first pull requests look like (Insights → Dependency graph → Dependabot shows each
  job and its errors). Checked locally: the YAML, that every directory exists and holds its
  manifest, that every manifest is covered, that every `ignore` names a real dependency, and that
  `make check-pins` accepts the Dependabot format (`pr5-dependabot-checks.txt`).
- **A risk for the `uv` entry:** Dependabot runs its own uv version, and `required-version =
  "==0.13.12"` may make it refuse to lock. If the Dependabot tab shows that error, the choice
  (loosen `required-version` to a range, or update Python packages by hand) is made in a pull
  request of its own.
- **Digests under an unchanged tag:** Dependabot moves a digest when it moves the tag
  (`3.12.16-slim-trixie` to `3.12.17-slim-trixie`). A rebuild of the same tag (a Debian security
  fix) is not documented to be proposed, so it is treated as not covered: if the image scan
  reports a fixed HIGH or CRITICAL in a base package, move the digest by hand.
- Dependabot does not update `docs/versions.md`, `engines.node` or the ADRs. Before merging a
  Dependabot pull request, the owner (or the agent) adds one `docs:` commit to its branch that
  updates `docs/versions.md`. Dependabot stops rebasing a branch someone else has pushed to, so
  this is the last step before merging.
- Every merge publishes three images, so a week with three Dependabot pull requests means three
  releases. This is accepted: each release is the scanned image of a commit on `main`, and GHCR
  storage for public packages is free.
- The scanner images in the `Makefile` and the pre-commit hooks are updated by hand, for now at the
  start of each phase. Terraform providers (Phase 3) get a `terraform` entry when they exist.
- Dependabot alerts and security updates are repository settings, not part of this file; the owner
  turns them on (runbook step 4). Version updates need no setting: the file enables them.
