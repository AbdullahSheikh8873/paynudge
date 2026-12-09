# Runbook: GitHub repository settings (Phase 2)

These settings live in the GitHub web interface, not in the repository, so they are changed by
the owner by hand and recorded here. The agent only reads them (`gh api`, read-only).
Take a screenshot after each change and save it in `docs/evidence/p2/`.

Decided in the Phase 2 plan (D11, D12, D13; ADR 0014).

## Current values (read on 2026-12-09, after step 2)

| Setting | Value |
|---|---|
| Ruleset `protect-main` (target: default branch) | Active; restrict deletions; block force pushes; require a pull request (0 approvals); **require linear history**; **required checks `lint`, `test`, `build`, `secrets`, `dockerfile`, `deps`, `iac` (source GitHub Actions)**; "require branches up to date" off; no bypass list. Allowed merge methods: **rebase** only |
| Actions → General → Workflow permissions | Read repository contents (`read`); Actions may not approve pull requests |
| Actions → General → Require actions pinned to a full-length commit SHA | **On** |
| Actions → General → Fork pull request workflows | **Require approval for all external contributors** |
| Code security → Secret scanning and push protection | On |
| Code security → Dependabot alerts and security updates | Off |
| Actions secrets and variables | None (0 and 0) |

Evidence: `ruleset-step2.png` (and `ruleset-step1.png` before it), `actions-settings.png`. The
step 2 check below printed `["rebase"]` and the seven check names on 2026-12-09.

On 2026-12-07, before step 1: no required checks, no linear history, SHA pinning off.
After step 1 (2026-12-09): `lint`, `test`, `build` required; merge, squash and rebase still
allowed. Step 1 item 4 (rebase only) was done together with step 2.

Phase 2 PR 3 adds the image scan to the existing `build` job, so it needs no settings change.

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

## Later steps (added by the pull requests that need them)

- After PR 4 (first release run): make the packages `paynudge-api`, `paynudge-web` and
  `paynudge-worker` on GHCR public and link them to the repository.
- PR 5: turn on Dependabot alerts and Dependabot security updates.

## Undo

Every setting above can be switched back on the same page. If a broken required check blocks all
merges, fix the workflow in a pull request; do not add a bypass.
