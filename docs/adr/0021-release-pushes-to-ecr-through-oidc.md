# 0021. The release pushes to ECR through the OIDC role, with the role ARN as a secret

- Status: Accepted
- Date: 2026-12-17

## Context
Spec Phase 3 task 6: switch the release workflow from GHCR to Amazon ECR, using the OIDC role (ADR
0020). P3-AC-01: no AWS keys in GitHub; CI assumes a role through OIDC. P3-AC-06: images in ECR with
immutable SHA tags. Three constraints come from this repository:

- **It is public, and so are its Actions logs.** The owner keeps the account ID out of the repository
  and the logs. The role ARN and the ECR registry host both contain it.
- ADR 0016 is kept: the push job loads the tar that was scanned and checks it against the registry.
- No new tool without approval (CLAUDE.md rule 9). ADR 0016 already dropped `docker/login-action` to
  use one third-party action fewer.

## Options considered
**Signing in to AWS**
1. `aws-actions/configure-aws-credentials`: AWS's own action, widely used. A new third-party action,
   and it writes the credentials into the job's environment for every later step.
2. **The AWS CLI already on the runner**: GitHub's OIDC token goes into a temporary file, and
   `AWS_ROLE_ARN` plus `AWS_WEB_IDENTITY_TOKEN_FILE` make the CLI call AssumeRoleWithWebIdentity
   itself. No new action, and the keys live only inside the CLI calls of one step.

**Where the role ARN is stored**
1. A repository **variable** `AWS_ROLE_ARN`, as spec Section 9.3 lists. GitHub prints a step's
   environment, including variables, in the log, and does not mask it. The account ID would be in
   every public release log.
2. **A repository secret `AWS_ROLE_ARN`**. GitHub replaces it with `***` wherever it appears in the
   log. The ARN is not a credential: the trust policy, not secrecy, protects the role. The secret is
   used only to hide the account ID.

## Decision
CLI option 2 and secret option 2, in one step of the `push` job (`.github/scripts/ecr-push.sh`):

1. Check that `AWS_ROLE_ARN` is the ARN of `paynudge-github-actions`; take the account ID from it and
   mask it with `::add-mask::` (the registry host is `<account ID>.dkr.ecr.ap-southeast-1.amazonaws.com`).
2. Check the tag with `push-image.sh --dry-run` before signing in.
3. Fetch the job's OIDC token (audience `sts.amazonaws.com`) into a mode-700 temporary directory;
   mask it too.
4. Let the CLI assume the role; print only the role and session name.
5. `docker login` to ECR with its own `DOCKER_CONFIG` in that directory, run `push-image.sh`, then
   log out and delete the directory on any exit.

The job's permissions change from `packages: write` to `id-token: write`. The `scan` job does not
change. **The region and the registry are not settings:** the region is fixed in the code (ADR 0018),
and the registry follows from the account ID. One secret is the only GitHub setting.

`push-image.sh` changes in three ways:
- The image is `<registry>/paynudge/<name>:<sha>`, matching the ECR repositories.
- **A re-run of the job does not fail on ECR's immutable tags.** If the tag already holds the scanned
  configuration, nothing is pushed; if it holds another image, the job fails.
- Its own log lines and the job summary name `paynudge/<name>:<sha>` without the host. It is not
  documented whether masking also covers job summaries.

## Consequences
- P3-AC-01 and P3-AC-06 can be shown after the first run on `main`: the trust policy, the secrets list
  (one secret, no AWS key), the run log (`signed in as paynudge-github-actions/...`) and the ECR tags.
- **Deviation from spec 9.3:** `AWS_ROLE_ARN` is a secret, not a variable, and there are no
  `AWS_REGION` or `ECR_REGISTRY` variables. Phase 5 adds `APP_HOST` and `INSTANCE_TAG` only if the
  deploy job needs them, and keeps any value that contains the account ID or the owner's IP secret.
- Docker's own output (`The push refers to repository [...]`) still names the registry host. It is
  masked on GitHub only because step 1 registered the mask first.
- **GHCR gets no new images.** The packages already published stay public and keep their old tags.
- The AWS CLI version is whatever the runner image ships; it is not pinned. The call is two plain
  CLI commands that have not changed in years.
- If GitHub's token request fails, the step fails before anything is pushed. Re-run the whole workflow
  (the image artifact lasts one day, ADR 0016).
- **Closed on 2026-12-17:** whether ECR's lifecycle rule (keep 20 images) counts the build
  attestation that Docker's containerd image store pushes inside each index. Release run #10, the
  first to ECR, pushed exactly one image to each of `paynudge/api`, `paynudge/web` and
  `paynudge/worker`, tagged only with the full merge SHA, with the manifest type
  `application/vnd.docker.distribution.manifest.v2+json`: a single image manifest, no index and no
  attestation (checked by the owner in the ECR console after the run).
  Each release therefore counts once, and the rule keeps the last 20 releases.
