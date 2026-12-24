# Runbook: GitHub repository settings (Phase 2)

These settings live in the GitHub web interface, not in the repository, so they are changed by
the owner by hand and recorded here. The agent only reads them (`gh api`, read-only).
Take a screenshot after each change and save it in `docs/evidence/p2/`.

Decided in the Phase 2 plan (D11, D12, D13; ADR 0014, ADR 0017).

## Current values (read on 2026-12-09 after step 2; packages after step 3 and Dependabot after step 4, 2026-12-10)

| Setting | Value |
|---|---|
| Ruleset `protect-main` (target: default branch) | Active; restrict deletions; block force pushes; require a pull request (0 approvals); **require linear history**; **required checks `lint`, `test`, `build`, `secrets`, `dockerfile`, `deps`, `iac` (source GitHub Actions)**; "require branches up to date" off; no bypass list. Allowed merge methods: **rebase** only |
| Actions → General → Workflow permissions | Read repository contents (`read`); Actions may not approve pull requests |
| Actions → General → Require actions pinned to a full-length commit SHA | **On** |
| Actions → General → Fork pull request workflows | **Require approval for all external contributors** |
| Code security → Secret scanning and push protection | On |
| Advanced Security → Dependency graph | On (automatic dependency submission: Disabled) |
| Advanced Security → Dependabot alerts | **On** (step 4); auto-triage rules: 1 rule enabled (GitHub's default) |
| Advanced Security → Malware alerts | Off (not part of step 4) |
| Advanced Security → Dependabot security updates | **On** (step 4); grouped security updates **Off** |
| Dependabot version updates | Enabled by `.github/dependabot.yml` once it is on `main` (Phase 2 PR 5); no setting needed. Before the merge the page offers "Create dependabot.yml" |
| Labels for Dependabot | `dependencies`, `python`, `javascript`, `docker`, `github-actions` created (step 4) |
| Actions secrets and variables | None (0 and 0) until Phase 3 PR "release to ECR"; then **one repository secret, `AWS_ROLE_ARN`**, and no variables (step 5). Phase 5: four more secrets, in the environment `prod` only (step 6) |
| GHCR packages `paynudge-api`, `paynudge-worker`, `paynudge-web` | Linked to `paynudge`, **Public**, one tag each: the full SHA of the first release commit (step 3) |

Evidence: `ruleset-step2.png` (and `ruleset-step1.png` before it), `actions-settings.png`. The
step 2 check below printed `["rebase"]` and the seven check names on 2026-12-09. Step 3:
`pr4-ghcr-paynudge-*.png`, `pr4-ghcr-tags.txt`, `pr4-release-run-artifacts.png`
([pr4-release-evidence.md](../evidence/p2/pr4-release-evidence.md)). Step 4 (before merging
PR 5): `pr5-dependabot-settings.png`; the five labels checked with `gh label list`.

On 2026-12-07, before step 1: no required checks, no linear history, SHA pinning off.
After step 1 (2026-12-09): `lint`, `test`, `build` required; merge, squash and rebase still
allowed. Step 1 item 4 (rebase only) was done together with step 2.

Phase 2 PR 3 adds the image scan to the existing `build` job, so it needs no settings change.
Phase 2 PR 4 adds `release.yml`, which runs on `main` only. Its jobs are not pull-request checks
and must **not** be added to the ruleset (a required check that never runs on a pull request
would block every merge). It needs step 3 below after its first run.

## Step 1 — after Phase 2 PR 1 has run once

Required status checks can only be selected after they have reported at least once, so this step
comes after the first run of `pr.yml` on PR 1.

Settings → Rules → Rulesets → `protect-main` → Edit:

1. **Require status checks to pass**: on. Add `lint`, `test` and `build`, each with the source
   **GitHub Actions** (so no other app or token can post a fake green status with that name).
2. **Require branches to be up to date before merging**: leave **off** (owner's decision:
   one pull request at a time makes it unnecessary).
3. **Require linear history**: on.
4. **Require a pull request before merging** → Allowed merge methods: **Rebase** only.
   Required approvals stay at **0** (a solo owner cannot approve their own pull request).
5. **Bypass list**: leave empty.
6. Save, and take the screenshot `docs/evidence/p2/ruleset-step1.png`.

The merge commits already on `main` stay; linear history applies to new merges only. From now on
the "Rebase and merge" button is the only one offered.

Settings → Actions → General:

7. **Require actions to be pinned to a full-length commit SHA**: on. `make check-pins` checks
   the same rule in CI; the setting also stops a run that slips past it.
8. **Fork pull request workflows from outside collaborators**: "Require approval for all
   outside collaborators".
9. Keep **Workflow permissions: Read repository contents** and keep "Allow GitHub Actions to
   create and approve pull requests" **off** (both already set).
10. Screenshot: `docs/evidence/p2/actions-settings.png`.

Check from WSL (read-only):

```bash
gh api repos/AbdullahSheikh8873/paynudge/rulesets --jq '.[].id' \
  | xargs -I{} gh api repos/AbdullahSheikh8873/paynudge/rulesets/{} --jq '.rules[] | .type'
gh api repos/AbdullahSheikh8873/paynudge/actions/permissions
```

The first command should list `required_status_checks` and `required_linear_history`; the second
`"sha_pinning_required":true`.

## Step 2 — after Phase 2 PR 2 has run once

Ruleset `protect-main` → Require status checks to pass → add `secrets`, `dockerfile`, `deps` and
`iac` (source GitHub Actions). The list is then the seven jobs of spec Section 9.1:
`lint`, `test`, `secrets`, `dockerfile`, `deps`, `iac`, `build`.
Keep "Require branches to be up to date" off. If step 1 item 4 is still open, do it now.
Screenshot: `docs/evidence/p2/ruleset-step2.png`.

Check from WSL (read-only); it should print `["rebase"]` and the seven names (plus an empty `[]`
line for the pull-request rule):

```bash
gh api repos/AbdullahSheikh8873/paynudge/rulesets --jq '.[].id' \
  | xargs -I{} gh api repos/AbdullahSheikh8873/paynudge/rulesets/{} \
    --jq '.rules[] | select(.type=="required_status_checks" or .type=="pull_request") | .parameters | (.required_status_checks // [] | map(.context)), (.allowed_merge_methods // empty)'
```

## Step 3 — after Phase 2 PR 4 is merged and the first release run is green

The first run of `release.yml` on `main` creates the three container packages
(`paynudge-api`, `paynudge-worker`, `paynudge-web`) under the owner's account
([ADR 0016](../adr/0016-release-pushes-the-scanned-image.md)). According to GitHub's
documentation, a package that a workflow publishes with `GITHUB_TOKEN` is **linked to the
repository automatically**, but a new package starts **private**. Decision D11: make them public,
so the examiner (and the EC2 host in Phase 5) can pull them without a token.

If the release run is red, do not do this step: the fix is a small follow-up pull request first.

For each of the three packages (profile → **Packages** → `paynudge-<name>`):

1. **Check the link.** The package page shows the repository `paynudge` near the top. If it shows
   **Connect repository** instead, click it and choose `paynudge`.
2. **Check Actions access.** **Package settings** → **Manage Actions access**: `paynudge` is
   listed with the role **Admin** or **Write**. Without it, the next release cannot push a new
   version.
3. **Make it public.** **Package settings** → **Danger Zone** → **Change visibility** →
   **Public**, type the package name, confirm. **This cannot be undone**: a public package cannot
   be made private again. The images contain no secrets (runtime secrets come from the environment,
   ADR 0003), and the repository that builds them is already public.
4. Screenshot the package page showing **Public** and the single SHA tag:
   `docs/evidence/p2/pr4-ghcr-paynudge-<name>.png`.

Then save the release evidence (`docs/evidence/p2/pr4-release-evidence.md` lists the files):

5. The run page of that release run, with the **Artifacts** section showing `sbom-paynudge-api`,
   `sbom-paynudge-worker` and `sbom-paynudge-web` (P2-AC-03): `pr4-release-run-artifacts.png`.
6. The tag list (P2-AC-05). Each package should list exactly one tag, the 40-character SHA of the
   merge commit, and no `latest`. Read it from the registry without logging in (this also shows
   the packages are public): `bash docs/evidence/p2/pr4-ghcr-tags.sh`, output in
   `docs/evidence/p2/pr4-ghcr-tags.txt`. The alternative, `gh api
   users/AbdullahSheikh8873/packages/container/paynudge-<name>/versions`, needs the
   `read:packages` scope (`gh auth refresh --scopes read:packages`).
7. Check an anonymous pull works: `docker logout ghcr.io`, then
   `docker pull ghcr.io/abdullahsheikh8873/paynudge-api:$(git rev-parse origin/main)`.

Done on 2026-12-09/10 for release run #1 (commit `8afecbe`). Note: the package page shows a grey
**Latest** badge next to the version. That is GitHub's marker for the newest version of a
package, not an image tag; the tag list (item 6) shows the only tag is the SHA.

## Step 4 — Dependabot (Phase 2 PR 5)

Version updates need no setting: `.github/dependabot.yml` turns them on as soon as it is on
`main` ([ADR 0017](../adr/0017-dependency-updates-with-dependabot.md)). Alerts and security
updates are settings.

**Before merging PR 5**, create the labels the file uses. Dependabot does not create custom
labels; a pull request opened before they exist simply has no labels. From WSL:

```bash
gh label create dependencies   --color 0366d6 --description "Dependency update (Dependabot)"
gh label create python         --color 2b67c6 --description "Python packages (apps/api, uv)"
gh label create javascript     --color f1e05a --description "npm packages (apps/web)"
gh label create docker         --color 21ceff --description "Base images and Compose images"
gh label create github-actions --color 000000 --description "GitHub Actions"
```

**Settings → Advanced Security** (left sidebar, section "Security and quality"), in the
**Dependabot** part of the page:

1. **Dependency graph**: must be on (it is on by default for public repositories).
2. **Dependabot alerts** → **Enable**. Alerts appear under **Security → Dependabot**, visible only
   to people with write access; they are not public.
3. **Dependabot security updates** → **Enable**. Dependabot then opens a pull request for an
   alert that has a fix, even outside the weekly schedule and without the 7-day cooldown. It uses
   the labels and commit message of the matching entry in `dependabot.yml`.
4. **Grouped security updates**: leave **off** (each security fix stays its own pull request, so it
   can be merged at once).
5. **Dependabot version updates**: shows **Enabled** (or a link to `dependabot.yml`) after the
   merge; nothing to click.
6. Screenshot: `docs/evidence/p2/pr5-dependabot-settings.png`.

The same part of the page also has **Malware alerts** (off) and **Dependabot auto-triage rules**
(GitHub's default rule enabled). Step 4 leaves both as they are.

Done on 2026-12-10, before merging PR 5: the five labels, items 1–4 and the screenshot. Item 5
can only be seen after the merge.

**After merging PR 5:** Insights → Dependency graph → **Dependabot** lists the five entries
(`uv`, `npm`, `docker`, `docker-compose`, `github-actions`) with "Last checked" and any error.
Screenshot it once each entry has run: `docs/evidence/p2/pr5-dependabot-jobs.png`. An error in
the `uv` entry about `required-version` is a known risk (ADR 0017): report it, do not change
`pyproject.toml` in a hurry.

Dependabot will open its first pull requests within minutes or hours. They are expected. Handle
them one at a time as below, after PR 5 is merged and its release run is green.

## Step 5 — the AWS role for the release (Phase 3, before merging "release to ECR")

The release workflow signs in to AWS through GitHub OIDC
([ADR 0021](../adr/0021-release-pushes-to-ecr-through-oidc.md)). It needs one setting: the ARN of the
role `paynudge-github-actions`, created by the bootstrap (ADR 0020). It is a **secret**, not a
variable, only because it contains the account ID and the repository's logs are public. It is not a
credential, and no AWS key is ever stored in GitHub.

**Before merging the PR**, from WSL, signed in to AWS with `aws login` and to GitHub with `gh`. The
value goes from Terraform straight into GitHub through a pipe, so it is never shown or typed:

```bash
cd /mnt/d/Project-Devops/PayNudge
terraform -chdir=infra/terraform/bootstrap output -raw github_actions_role_arn \
  | gh secret set AWS_ROLE_ARN --repo AbdullahSheikh8873/paynudge
gh secret list --repo AbdullahSheikh8873/paynudge        # AWS_ROLE_ARN, and nothing named like an AWS key
gh variable list --repo AbdullahSheikh8873/paynudge      # empty
```

Without the secret, the merge's release run fails in the `push` jobs with `AWS_ROLE_ARN must be the
ARN of the role paynudge-github-actions`, before anything signs in. Set it, then re-run the whole
workflow.

**After the merge**, when the release run is green (P3-AC-01, P3-AC-06):

1. In the run, open one `push` job and its step `Push paynudge-api:<commit SHA> to ECR through the OIDC
   role`. Check: `signed in as paynudge-github-actions/paynudge-release-<run id>-api`; every registry
   host shows as `***`; no 12-digit number anywhere. Screenshot: `docs/evidence/p3/p3-release-push-log.png`.
2. The job summary of each `push` job shows `paynudge/<name>:<full SHA>`, `pushed` and the matching
   configuration digest.
3. The tags in ECR (read-only):

   ```bash
   for name in api web worker; do
     aws ecr describe-images --repository-name "paynudge/$name" \
       --query 'imageDetails[].[imageTags[0],imageManifestMediaType,imageSizeInBytes]' --output text
   done
   ```

   Each repository holds the full 40-character merge SHA as its only tag, and no `latest`. Note how
   many rows each has (one release can show as one to three entries: the index, the image and a build
   attestation; ADR 0021, "Open").
4. Console screenshot of one repository's image list, account ID covered:
   `docs/evidence/p3/p3-ecr-images.png`.

## Step 6 — the `prod` environment for deployments (Phase 5, before merging "deploy workflow")

The deploy job runs in the GitHub environment `prod`
([ADR 0027](../adr/0027-deploy-workflow-and-smoke-test.md)). **Do all of this before the merge: merging
starts the first automatic deployment.**

One block for WSL, signed in to GitHub (`gh auth status`) and to AWS (`aws login`, `AWS_PROFILE` set; the
host name is read from the Terraform state in S3). It shows no secret. It can be run again: it then makes
a new smoke-test user and replaces the secrets.

```bash
(
set -euo pipefail
cd /mnt/d/Project-Devops/PayNudge
git fetch -q origin && git switch -q ci/p5-deploy && git pull -q --ff-only
REPO=AbdullahSheikh8873/paynudge
ENV_API="repos/$REPO/environments/prod"
export AWS_REGION=ap-southeast-1

echo "== 1. Environment prod, deployments from main only"
gh api -X PUT "$ENV_API" --input - --jq '"environment: " + .name' \
  <<<'{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}'
if ! gh api "$ENV_API/deployment-branch-policies" --jq '.branch_policies[].name' | grep -qx main; then
  gh api -X POST "$ENV_API/deployment-branch-policies" -f name=main -f type=branch --jq '"branch: " + .name'
fi

echo "== 2. Smoke-test user on the live site"
export APP_HOST SMOKE_EMAIL SMOKE_PASSWORD
APP_HOST="$(terraform -chdir=infra/terraform/envs/prod output -raw site_hostname)"
SMOKE_EMAIL="smoke-$(date -u +%Y%m%d%H%M%S)@example.com"
SMOKE_PASSWORD="$(openssl rand -hex 24)"
jq -n '{email: env.SMOKE_EMAIL, password: env.SMOKE_PASSWORD, name: "Smoke test"}' \
  | curl -sS -o /dev/null -w 'register: HTTP %{http_code}\n' -H 'Content-Type: application/json' \
      --data @- "https://$APP_HOST/api/v1/auth/register"

echo "== 3. The smoke test itself, against the live site"
bash .github/scripts/smoke-test.sh

echo "== 4. The four environment secrets"
terraform -chdir=infra/terraform/bootstrap output -raw github_deploy_role_arn \
  | gh secret set AWS_DEPLOY_ROLE_ARN --env prod --repo "$REPO"
for name in APP_HOST SMOKE_EMAIL SMOKE_PASSWORD; do
  printf '%s' "${!name}" | gh secret set "$name" --env prod --repo "$REPO"
done

echo "== 5. Check (read-only)"
gh api "$ENV_API" --jq '"protection rules: " + ([.protection_rules[].type] | join(","))'
gh api "$ENV_API/deployment-branch-policies" --jq '"branches: " + ([.branch_policies[].name] | join(","))'
gh secret list --env prod --repo "$REPO"
echo "ALL DONE"
)
```

Expected: `environment: prod`; `branch: main` (first run only); `register: HTTP 201`; three `smoke-test: OK`
lines and `smoke-test: passed`; `protection rules: branch_policy` (nothing about reviewers);
`branches: main`; the four secret names; `ALL DONE`. If `ALL DONE` is missing, the block stopped at the
step above it.

The same settings with buttons: Settings → Environments → **New environment** → `prod` → **Configure
environment**. **Required reviewers** and **Wait timer** stay off. **Deployment branches and tags** →
**Selected branches and tags** → **Add deployment branch or tag rule** → Ref type **Branch**, pattern
`main` → **Add rule**. Screenshots:
`docs/evidence/p5/p5-prod-environment-branch-rule.png` and `p5-prod-environment-secrets.png`.

**After the merge:** Actions → **release** → the run → job **deploy / deploy to prod**. The repository's
front page shows the history under **Deployments** → `prod` (P5-AC-06).

## Handling a Dependabot pull request

Dependabot pull requests come from a branch in this repository (`dependabot/...`), run `pr.yml`
like any other pull request (read-only token, no secrets: the workflow uses none) and need the
same seven checks. Nothing merges on its own: no auto-merge, no bypass, 0 approvals.

1. **Read it.** The description lists each update with its release notes. Check that "Files
   changed" touches only the manifests of that ecosystem (and, for actions, only `uses:` lines
   whose new SHA has a version comment). Labels and the title prefix (`chore(deps)`,
   `chore(deps-dev)`, `ci(deps)`) show which entry opened it.
2. **Wait for the seven checks.** Green: go on. Red: open the failing job; reproduce it locally
   with the same target (`gh pr checkout <number>`, then `make lint`, `make test`, `make build
   scan-images` …). A small fix can be pushed to the Dependabot branch as an ordinary commit; a
   bigger one means closing the pull request (see "major" below).
3. **Record the versions.** Add one `docs:` commit to the branch that updates
   `docs/versions.md` (and `engines.node` in `apps/web/package.json` if the node image moved).
   After someone else pushes to its branch, Dependabot no longer rebases it, so do this last.
4. **Merge with "Rebase and merge"** (the only button). "Require branches to be up to date" is
   off, so a branch that is only behind `main` can be merged. If GitHub reports a conflict:
   comment `@dependabot rebase` when nobody else has pushed to the branch; otherwise
   `@dependabot recreate` (this drops the extra commits; add the `docs:` commit again).
5. **Watch the release run.** Every merge publishes three new images; the release badge in the
   README shows the result.

One Dependabot pull request at a time: each merge changes `main`, and Dependabot rebases the
others itself.

**A major version bump** comes as a pull request of its own (minor and patch are grouped).
Python minor and major, Node.js major, PostgreSQL major, the uv image and `uv_build` never come:
`dependabot.yml` ignores them (ADR 0017), and such a change is planned in a pull request of its
own with an ADR. For any other major:

- Read the upstream changelog or migration guide before looking at CI. Green checks show it
  builds and the tests pass, not that nothing changed in behaviour.
- If it needs code changes, close the pull request and do the upgrade in a planned pull request
  (`chore:` or `fix:`), with the changes and the tests together.
- If it should not happen now, close it with the comment `@dependabot ignore this major version`
  (on a grouped pull request: `@dependabot ignore <dependency name> major version`) and write
  one line in `docs/versions.md` saying why the older major is kept.
- Never merge a major only because the checks are green.

While the Gitleaks drill branch of Phase 2 PR 6a existed, every pull request, Dependabot's
included, failed the `secrets` check (it scans all branches), so nothing was merged until it was
gone. The drill is over: PR #16 was closed without merging and `drill/p2-gitleaks` was deleted on
2026-12-09 (about 23:06 UTC); the next pull request's `secrets` check was green (run
48434702978, `docs/evidence/p2/p2-gitleaks-drill-log.md`). A future secret drill branch has the
same effect: delete it before merging anything else.

## Undo

Every setting above can be switched back on the same page. If a broken required check blocks all
merges, fix the workflow in a pull request; do not add a bypass.
