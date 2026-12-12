# 0015. Security gates, failure policy and accepted exceptions

- Status: Accepted
- Date: 2026-12-09 (Phase 2 PR 2); extended 2026-12-09 for the image scan and SBOMs (Phase 2 PR 3)
  and for the release workflow (Phase 2 PR 4, ADR 0016); updated 2026-12-10 after the drills and
  the timing measurement (Phase 2 PR 7)

## Context
Spec Sections 2.1, 9.1 and 10 (SEC-01, SEC-02) require secret scanning, dependency and
configuration scanning, Dockerfile linting and "a severity-based failure policy". The spec gives
the thresholds for Trivy but not how findings are reported, what happens when no fix exists, or
how an exception is recorded. The repository is public: logs and artifacts can be read by anyone.

Facts found while building it (Phase 2 plan, gaps G1, G2 and G5):

- Trivy `config` (0.77.0) has no Docker Compose scanner. Its misconfiguration scanners are
  azure-arm, cloudformation, dockerfile, helm, kubernetes, terraform, terraformplan-json,
  terraformplan-snapshot and ansible (`trivy config --help`).
- Trivy sends anonymous usage data to Aqua unless `--disable-telemetry` is given.
- Trivy's `fs` scanner also looks for secrets by default; its output would be a second place a
  real secret could be printed.
- The spec puts the image scan in the release workflow only (Section 9.2), but P2-AC-02 needs a
  *pull request* with a vulnerable base image to be blocked (G1). Trivy `fs` reads lock files, not
  base images, so the pull-request pipeline needs an image scan too.
- Trivy and Grype use different databases and rate severities differently: on the same api image
  Trivy reports 54 HIGH and Grype 82 High (`docs/evidence/p2/pr3-make-scan-images-sbom.txt`).
  Two gates on the same question would disagree (G5).

## Decision

### The gates (pull requests; `make scan` runs the same locally)

| CI job | Make target | Tool | Fails on | Reported only |
|---|---|---|---|---|
| `secrets` | `scan-secrets` | Gitleaks 8.30.1 | any finding, in the PR's commits and in the full history of every branch and tag | — |
| `dockerfile` | `scan-dockerfiles` | Hadolint 2.16.1 | error level (`.hadolint.yaml`), including a base image outside Docker Hub and GHCR | warnings, info |
| `deps` | `scan-deps` | Trivy 0.77.0 `fs` on `uv.lock` and `package-lock.json` | CRITICAL with a fix available (`--ignore-unfixed`) | HIGH, and anything without a fix |
| `iac` | `scan-config` | Trivy 0.77.0 `config` on Dockerfiles, later Terraform and Ansible | HIGH or CRITICAL | MEDIUM and below |
| `build` | `scan-images` (after `make build`) | Trivy 0.77.0 `image` on the api, worker and web runtime images | CRITICAL with a fix available (`--ignore-unfixed`), in any of the three | HIGH, and anything without a fix |
| `build` | `sbom` | Syft 1.57.2 (SPDX JSON per image), then Grype 0.122.1 on each SBOM | never (report only) | every Grype finding |

The image scan is part of the `build` job, not a job of its own: it scans the images that job has
just built, and the `build` check is already required, so no new ruleset step is needed.

The release workflow (`release.yml`, Phase 2 PR 4) applies **the same gate with the same targets**
after every merge to `main`: one job per image runs `make build`, `make scan-images` and
`make sbom` with `IMAGE_TAG` set to the full git SHA, keeps each SBOM as its own artifact for 90
days (P2-AC-03), and a separate push job publishes to GHCR only images that passed, as the saved tar
that was scanned. The design is in [ADR 0016](0016-release-pushes-the-scanned-image.md).

### Why CRITICAL-with-a-fix for dependencies and images, but HIGH for configuration
A dependency CVE that has no fixed release cannot be fixed by us; failing on it would block every
pull request until upstream acts, and the team would learn to ignore red builds. A CRITICAL with
a fix is always actionable: bump the version. HIGH findings are shown on every run so they are
seen and fixed in normal work. Misconfigurations are our own code and always fixable, so the bar
is lower: HIGH fails.

The same reasoning applies to images, and more strongly: most findings are in the Debian base
packages, and many are marked "affected" or "will not fix" by Debian. A CRITICAL with a Debian or
upstream fix means the base image digest is out of date: move it to a newer digest (from Phase 2
PR 5 Dependabot proposes a newer tag with its digest; a rebuild under the same tag is moved by
hand, ADR 0017).

### How the images are scanned
- `make image-tars` saves each image with `docker save` to `~/.cache/paynudge/images/<name>.tar`
  (outside the repository, so the source scans never walk them). The scanners read the tars
  through a read-only mount. **No scanner container gets the Docker socket**, which would give it
  root on the host; the tar is also exactly the image that was built, not a registry copy.
  A tar is saved again only when the image ID has changed, so `scan-images` and `sbom` share one
  `docker save` (`.github/scripts/save-images.sh`).
- Trivy `image` runs with `--scanners vuln` (as `fs`: no secret scanning, Gitleaks is the one
  secret gate; the images are built from the repository Gitleaks scans) and the same
  `.trivyignore.yaml`. Every image is scanned and reported before the gate decides, so one red run
  shows the findings of all three. The text report shows only the detailed table
  (`--table-mode detailed`, marked experimental in 0.77.0): the summary table lists about 100
  Python packages with 0 findings and would fill the job summary; the JSON report has everything.
- Syft writes one SPDX 2.3 JSON SBOM per image (`reports/sbom-<name>.spdx.json`), named
  `paynudge-<name>` with the image tag as version. SPDX is the format the spec names.
- Grype scans the SBOM, not the image, as the spec says (Section 9.2). It is **report only**
  (G5): Trivy is the one gate, so a pull request has one clear reason to be red; Grype is a second
  opinion from a second database, shown in the job summary and kept in the artifact. If the two
  disagree on a CRITICAL, that is a reason to look, not to block.
- Syft and Grype run with `--tmpfs /tmp:mode=1777` (their images have no `/tmp` a non-root user
  can write to, and Syft unpacks the layers there) and with the update check turned off
  (`SYFT_CHECK_FOR_APP_UPDATE=false`, `GRYPE_CHECK_FOR_APP_UPDATE=false`).
- Trivy's JSON report includes the image configuration (environment variables, labels). The
  images contain no secrets (runtime secrets come from the environment when a container starts,
  ADR 0003), so the public artifact exposes nothing new.

### Reports
Every scan prints a table in the job log and writes JSON to `reports/` (ignored by Git). CI adds
the table to the job summary and uploads `reports/` as an artifact kept for 14 days (the `build`
job's artifact, `reports-build`, also holds the three SBOMs). Nothing is uploaded to the Security
tab for now (it would need `security-events: write`).

### Keeping secrets out of public output
Gitleaks always runs with `--redact`. Trivy runs with `--scanners vuln` (fs) or misconfiguration
only (config), never `secret`: Gitleaks is the one secret gate. Trivy runs with
`--disable-telemetry`. Scanners run as the calling user with the repository mounted read-only.

### When a gate finds something
0. **Release (after a merge to `main`):** the `scan` job of that image is red, nothing is pushed
   for any of the three images (the `push` job needs all three), and the SBOM and reports are
   still uploaded. Fix it as for a pull request below; the next merge releases again.
1. **Pull request:** the check is red and, being required, blocks the merge. Fix it in the same
   pull request: upgrade the package (`uv lock --upgrade-package <name>`, `npm install
   <name>@<fixed>`), move the base image to a newer digest, or correct the Dockerfile.
2. **No fix yet, or a false positive:** add an entry to `.trivyignore.yaml` in a pull request of
   its own, with the narrowest scope (`paths` or `purls`), a `statement` explaining why it is
   accepted, and `expired_at` no more than 30 days ahead, so the finding fails the build again
   if nobody looks at it. A Hadolint rule is ignored inline (`# hadolint ignore=DLxxxx`) with a
   comment giving the reason. A Terraform misconfiguration check that contradicts a recorded
   design decision (not a temporary gap) is ignored inline on that one resource
   (`#trivy:ignore:AWS-xxxx`), with the reason in the comment and in an ADR, as spec P3-AC-04
   allows. A Gitleaks false positive is never ignored silently: it needs an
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
- Trivy AWS-0132 (HIGH, once, since Phase 3 PR 1): the Terraform state bucket uses SSE-S3, not a
  customer managed KMS key, which would cost 1 USD a month. Ignored inline in
  `infra/terraform/bootstrap/main.tf`; the reason is in [ADR 0018](0018-terraform-state-and-bootstrap.md).
  AWS-0089 (LOW, bucket access logging off) is reported and not ignored.
- Three more inline Terraform ignores since Phase 3 PR 2, in `infra/terraform/envs/prod`, each
  shown to hide a real finding when the ignore line is removed; the reasons are in
  [ADR 0019](0019-prod-environment.md): AWS-0132 (HIGH) on the backup bucket's encryption
  (SSE-S3, not KMS), AWS-0104 (CRITICAL) on the security group's one egress rule (all outbound,
  as the spec asks), and AWS-0178 (MEDIUM) on the VPC (no flow logs). Reported and not ignored:
  AWS-0089 (LOW) on the backup bucket and AWS-0033 (LOW, three times) on the ECR repositories
  (AES-256, not KMS).
- Image findings on 2026-12-09 (reported, not blocking): Trivy finds 0 CRITICAL and 54, 54 and 51
  HIGH in the api, worker and web images, all in Debian 13.8 base packages. Some of them (OpenSSL)
  already have a Debian fix (`3.5.10-1~deb13u1`), so the base image digests are due for an update.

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
- `make scan` reproduces every PR source check locally in about 3.5 minutes (the first run
  downloads the Trivy database, about 80 MB). `make build scan-images sbom` reproduces the
  `build` job: with the databases present, `scan-images` takes about 20 s and `sbom` about 40 s.
- The `deps` job caches the Trivy database per day; `build` only restores that cache (Trivy also
  stores its analysis of the image layers in the same directory, which should not be shared);
  `iac` downloads only the small check bundle.
- Grype's database is large: about 3.6 GB unpacked, and the first `make sbom` took about 4 minutes
  locally, most of it the download. It is not cached in CI yet: as for the build cache
  (ADR 0014), the pipeline duration is measured first (P2-AC-06), and a daily `actions/cache`
  entry is added only if the median is too long. On the runner it is much faster: the first run
  of PR 3 took 2 min 00 s for the whole `build` job, Grype download included (2 min 05 s for the
  pipeline). Measured in Phase 2 PR 7: the median pull-request run is 2 min 05 s (15 runs; 2 min
  17 s over the 11 runs with the image scan), so Grype's database stays uncached
  (`docs/evidence/p2/pr7-pr-run-times.txt`).
- `make sbom` needs about 4 GB in `~/.cache/grype` and about 260 MB in `~/.cache/paynudge/images`.
- A newly published CVE can turn an unrelated pull request red; for the images this includes a
  CVE in a Debian base package.
- While the Gitleaks drill branch (Phase 2 PR 6a) existed, the full-history scan of every other
  pull request failed too, because it scans every branch. After the owner's screenshots, PR #16
  was closed without merging and the branch `drill/p2-gitleaks` was deleted (2026-12-09, about
  23:06 UTC); the next pull-request run, 48434702978 (PR #17), had a green `secrets` check
  (`docs/evidence/p2/p2-gitleaks-drill-log.md`). The drill commit `33f1c74` stays reachable on
  GitHub through `refs/pull/16/head`, which the full-history scan does not fetch. Its key is fake,
  so nothing was revoked; a real key would have been revoked and rotated first ("A real secret"
  above).
