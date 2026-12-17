# 0016. The release workflow pushes the exact image it scanned

- Status: Accepted; the green path is confirmed by release run #1 on `main` (see "First run")
- Date: 2026-12-09 (Phase 2 PR 4); first-run result added 2026-12-10 (Phase 2 PR 5)

## Context
Spec Section 9.2 and Phase 2 task 2: after a merge to `main`, build the three runtime images, tag
each with the full git SHA, scan them with Trivy (fail on CRITICAL with a fix, report HIGH), make
a Syft SPDX JSON SBOM per image and scan it with Grype, then push to GHCR (ECR from Phase 3). The
acceptance criteria are P2-AC-03 (three SBOM artifacts per release run), P2-AC-04 (actions pinned
to a SHA, no `write-all`) and P2-AC-05 (SHA tags only, no `latest`); the Phase 2 plan publishes to
GHCR as public packages (D4, D11).

The pull-request `build` job already builds and scans the images with `make build`,
`make scan-images` and `make sbom` (ADR 0014, ADR 0015). Two questions are new:

1. Which job may write to the registry? A job with `packages: write` should run as little code as
   possible. Building runs the Dockerfiles (package installs), and scanning runs three scanner
   images; none of that needs to publish anything.
2. How do we know the pushed image is the scanned one? If the push job rebuilt the image, the
   result could differ (a new build attestation at least, and different layers if anything outside
   the lock files moved). Then the scan would describe an image nobody runs.

## Options considered
1. **One job builds, scans and pushes.** Simple, and the image never leaves the runner. But the
   whole job, including every build step and scanner, runs with a token that can publish packages.
2. **The scan job builds and scans; the push job builds again and pushes.** Least privilege, but
   the pushed image is a second build, not the one that was scanned.
3. **Push first under a temporary tag, scan from the registry, then add the SHA tag.** An unscanned
   image would be public for a while, and it needs a second, mutable tag (against P2-AC-05).
4. **The scan job saves the image as a tar (already done for the scanners, ADR 0015) and uploads
   it as an artifact only if the gate passed; the push job loads that tar, checks it, and pushes
   it.** Least privilege, and the pushed image is the scanned one.
5. **`docker/build-push-action` with a registry or GitHub Actions cache** (the spec says "buildx
   with registry cache"). The build would no longer be the Makefile's, and caching is deferred
   until the timings are measured (ADR 0014, P2-AC-06).

## Decision
Option 4. `.github/workflows/release.yml`, on push to `main` only:

- **`scan` job, a matrix over `api`, `worker`, `web`** (`fail-fast: false`, so all three are
  reported). Permissions: only the top-level `contents: read`. It runs
  `make build`, `make scan-images` and `make sbom` with `IMAGE_NAMES=<image>` and
  `IMAGE_TAG=<full commit SHA>`: the same targets and pinned scanner images as the pull-request
  `build` job, with no scanner command line in the workflow. It uploads:
  - `sbom-paynudge-<image>`: the SPDX JSON SBOM only, **kept 90 days** (three per run, P2-AC-03);
  - `reports-release-<image>`: the Trivy and Grype reports, 14 days (as in `pr.yml`);
  - `image-paynudge-<image>`: `<image>.tar` and `<image>.tar.id` (the image ID recorded by
    `save-images.sh`), 1 day. This step runs **only if the build, the Trivy gate and the SBOM all
    passed**. An image is never published without its SBOM.
- **`push` job, the same matrix, `needs: scan`**. It starts only when all three scan jobs passed,
  so a release publishes all three images or none. It is the only job with
  `packages: write` (plus `contents: read` to check out `push-image.sh`). Its steps:
  1. `actions/download-artifact` v8 downloads the tar; v8 fails if the artifact's digest differs
     from the one recorded at upload.
  2. `push-image.sh --dry-run` checks the tag **before** logging in: only a 40-character lower-case
     hexadecimal SHA is accepted; `latest`, a short SHA or any other tag is refused.
  3. `docker login ghcr.io` with this run's `GITHUB_TOKEN` through `--password-stdin` (no
     long-lived token, no secret to store; no `docker/login-action`, one third-party action fewer).
  4. `push-image.sh` loads the tar, checks that the loaded image has the **image ID that was
     scanned**, tags it `ghcr.io/<owner, lower case>/paynudge-<image>:<full SHA>`, pushes that one
     tag, then reads the manifest back from GHCR and checks that its **image configuration
     digest** equals the `Config` digest in the scanned tar. The digest and both checks go into
     the job summary.
  5. `docker logout ghcr.io`, always.
- `concurrency: { group: release, cancel-in-progress: false }`: one release at a time, and a
  running push is never cut off.
- `ubuntu-24.04`, `timeout-minutes` on both jobs, `persist-credentials: false` on every checkout,
  every action pinned to a full commit SHA (`make check-pins`, the repository's SHA-pinning
  setting).
- The Compose file names the images `paynudge-<name>:${IMAGE_TAG:-local}`, and `make build` passes
  `IMAGE_TAG` and builds only `IMAGE_NAMES`. Locally nothing changes (`local` is the default).

### Why both checks, and why the configuration digest
The image ID check proves that the tar loaded in the push job is the image the scan job built and
scanned (download-artifact's digest check already proves the file was not changed in transit).
The read-back proves the registry holds that image. Which digest to compare depends on Docker's
image store:

- With the **containerd image store** (used in WSL, Docker 29.1.3), the image ID is the digest of
  the OCI index, which is pushed unchanged: the GHCR digest equals the scanned image ID. The index
  also holds a build attestation, which the check skips (platform `unknown/unknown`).
- With the **classic store**, `docker push` compresses the layers, so the manifest digest is new,
  but the image configuration (which lists the digest of every uncompressed layer) is unchanged.

The configuration digest is the same in both cases, so that is what the script compares. Which
store the hosted runner uses is not known until the first run. The script handles both.

## First run (2026-12-09)
Release run #1, after the merge of PR 4 (commit `8afecbe`), was **green in 2 min 41 s**: the
three `scan` jobs and the three `push` jobs passed, and the run kept nine artifacts (three
`sbom-paynudge-*`, three `reports-release-*`, three `image-paynudge-*`). It created the packages
`paynudge-api`, `paynudge-worker` and `paynudge-web`, linked to the repository. The owner then made
them **Public** (runbook step 3). Read anonymously from the registry afterwards, each package has
exactly one tag, the full 40-character SHA of that commit, and no `latest`
(`docs/evidence/p2/pr4-release-evidence.md`).

This confirms what the pull request could not test: the GHCR login with the job's
`GITHUB_TOKEN` and `packages: write`, the first creation of the packages, the artifact hand-off
between the jobs, the push of the scanned tar with both digest checks passing, and the run time.

**Not demonstrated:** the red path on `main`. No release has had a failing scan yet, so "a red
scan stops every push" rests on `needs: scan`, on the tar being uploaded only after the gate and
the SBOM passed, and on the local simulation. INC-001 (Phase 2 PR 6b, #17,
[`docs/incidents/INC-001-vulnerable-base-image.md`](../incidents/INC-001-vulnerable-base-image.md))
demonstrated the red path on the pull-request side only: the same `make scan-images` gate failed
the `build` check for an old worker base image, and the red commit never reached `main`.

## Consequences
- Before the first run, a pull request could not run this workflow. It was checked before merging
  with actionlint and `make check-pins`, the tag rule (dry run with good and bad tags), and the
  whole flow locally, as both jobs, against a throw-away registry on 127.0.0.1 (build, gate and
  SBOM with the full SHA, the push from the tar with the local image removed, the read-back, a tar
  with the wrong image ID refused). Run #1 then covered the rest (above). Which Docker image store
  the hosted runner uses was not recorded; `push-image.sh` handles both.
- **Every merge to `main` publishes three images**, including merges of documentation and of
  Dependabot pull requests (ADR 0017). Old versions stay in GHCR; nothing prunes them in Phase 2.
- A new package created by a workflow is linked to the repository automatically, but it starts
  **private**. The owner made the three packages public after run #1 (D11). This cannot be undone
  (`docs/runbooks/github-settings.md`, step 3).
- GHCR tags can be overwritten. Re-running the `push` job for the same commit pushes the same
  image again (same digest), but nothing in GHCR stops a different image under the same tag.
  ECR's immutable tags (Phase 3) close this. Until then, only this workflow, on `main`, has
  `packages: write`.
- Each run keeps 9 artifacts: 3 SBOMs (90 days), 3 report sets (14 days), 3 image tars of about
  260 MB (1 day). After a day, re-running only the `push` job fails (the tar has expired). Re-run
  the whole workflow, which builds and scans again.
- If several merges land while a release runs, GitHub keeps only the newest waiting run. An
  intermediate commit then gets no images. That is acceptable: the newest `main` is what is
  released.
- No build cache: each release builds from scratch. Add a cache only if the measured time calls
  for it (ADR 0014).
- Phase 3 switches the `push` job to ECR: `id-token: write` and the OIDC role instead of
  `packages: write`; the `scan` job does not change. Done on 2026-12-17:
  [ADR 0021](0021-release-pushes-to-ecr-through-oidc.md). The GHCR login, the `GITHUB_TOKEN` and the
  owner argument of `push-image.sh` are gone; the tar hand-off and both digest checks are unchanged.
