# 0015. Security gates, failure policy and accepted exceptions

- Status: Accepted
- Date: 2026-12-09

## Context
Spec Sections 2.1, 9.1 and 10 (SEC-01, SEC-02) require secret scanning, dependency and
configuration scanning, Dockerfile linting and "a severity-based failure policy". The spec gives
the thresholds for Trivy but not how findings are reported, what happens when no fix exists, or
how an exception is recorded. The repository is public: logs and artifacts can be read by anyone.

Facts found while building it (Phase 2 plan, gaps G2 and G5):

- Trivy `config` (0.77.0) has no Docker Compose scanner. Its misconfiguration scanners are
  azure-arm, cloudformation, dockerfile, helm, kubernetes, terraform, terraformplan-json,
  terraformplan-snapshot and ansible (`trivy config --help`).
- Trivy sends anonymous usage data to Aqua unless `--disable-telemetry` is given.
- Trivy's `fs` scanner also looks for secrets by default; its output would be a second place a
  real secret could be printed.

## Decision

### The gates (pull requests; `make scan` runs the same locally)

| CI job | Make target | Tool | Fails on | Reported only |
|---|---|---|---|---|
| `secrets` | `scan-secrets` | Gitleaks 8.30.1 | any finding, in the PR's commits and in the full history of every branch and tag | — |
| `dockerfile` | `scan-dockerfiles` | Hadolint 2.16.1 | error level (`.hadolint.yaml`), including a base image outside Docker Hub and GHCR | warnings, info |
| `deps` | `scan-deps` | Trivy 0.77.0 `fs` on `uv.lock` and `package-lock.json` | CRITICAL with a fix available (`--ignore-unfixed`) | HIGH, and anything without a fix |
| `iac` | `scan-config` | Trivy 0.77.0 `config` on Dockerfiles, later Terraform and Ansible | HIGH or CRITICAL | MEDIUM and below |

The image scan (Trivy image, Syft, Grype) follows in Phase 2 PR 3 and will be added to this ADR.

### Why CRITICAL-with-a-fix for dependencies, but HIGH for configuration
A dependency CVE that has no fixed release cannot be fixed by us; failing on it would block every
pull request until upstream acts, and the team would learn to ignore red builds. A CRITICAL with
a fix is always actionable: bump the version. HIGH findings are shown on every run so they are
seen and fixed in normal work. Misconfigurations are our own code and always fixable, so the bar
is lower: HIGH fails.

### Reports
Every scan prints a table in the job log and writes JSON to `reports/` (ignored by Git). CI adds
the table to the job summary and uploads `reports/` as an artifact kept for 14 days. Nothing is
uploaded to the Security tab for now (it would need `security-events: write`).

### Keeping secrets out of public output
Gitleaks always runs with `--redact`. Trivy runs with `--scanners vuln` (fs) or misconfiguration
only (config), never `secret`: Gitleaks is the one secret gate. Trivy runs with
`--disable-telemetry`. Scanners run as the calling user with the repository mounted read-only.

### When a gate finds something
1. **Pull request:** the check is red and, being required, blocks the merge. Fix it in the same
   pull request: upgrade the package (`uv lock --upgrade-package <name>`, `npm install
   <name>@<fixed>`), move the base image to a newer digest, or correct the Dockerfile.
2. **No fix yet, or a false positive:** add an entry to `.trivyignore.yaml` in a pull request of
   its own, with the narrowest scope (`paths` or `purls`), a `statement` explaining why it is
   accepted, and `expired_at` no more than 30 days ahead, so the finding fails the build again
   if nobody looks at it. A Hadolint rule is ignored inline (`# hadolint ignore=DLxxxx`) with a
   comment giving the reason. A Gitleaks false positive is never ignored silently: it needs an
   ADR and an entry in a `.gitleaksignore` file (none exists).
3. **A real secret:** treat it as leaked even though the merge was blocked, because the branch is
   already public. Revoke and rotate it first, then remove it from the branch.
4. **A new CVE appears after merging:** the next pull request turns red even if it changed
   nothing related. That is intended; fix it there or in a separate small pull request.
   Dependabot (Phase 2 PR 5) proposes most of these upgrades first.

### Accepted now
- Hadolint DL3022 (three times): `COPY --from=api` names a build context, not a stage; Hadolint
  cannot see build contexts. Ignored inline in `apps/worker/Dockerfile` and `apps/web/Dockerfile`.
- Hadolint DL3067 (once): the web runtime stage copies the trimmed Node.js filesystem into
  `scratch` on purpose (keeps npm out of the image). Ignored inline.
- `.trivyignore.yaml` is empty.

### Not covered: Docker Compose files
Trivy config does not scan `deploy/local/docker-compose.yml` (and later `deploy/prod/`). The
owner chose to record the gap and rely on:
- review of every Compose change in a pull request;
- `docker compose config` in the `test` job (`make config`), which rejects invalid files;
- the hardening already in the file: `cap_drop: [ALL]`, `no-new-privileges`, `read_only`, ports
  published on `127.0.0.1` only, no published database or Redis port.

Custom Rego checks for Compose (option b) or a second tool such as KICS or Checkov (option c)
would close the gap; option b may be revisited at the end of Phase 2 if time is left.

## Consequences
- `make scan` reproduces every PR security check locally in about 3.5 minutes (the first run
  downloads the Trivy database, about 80 MB).
- The `deps` job caches the Trivy database per day; `iac` downloads only the small check bundle.
- A newly published CVE can turn an unrelated pull request red.
- While the Gitleaks drill branch (Phase 2 PR 6a) exists, the full-history scan of every other
  pull request fails too, because it scans every branch. The drill branch is deleted as soon as
  its screenshot is taken.
