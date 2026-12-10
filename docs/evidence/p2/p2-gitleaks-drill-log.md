# Drill log: Gitleaks blocks a fake AWS access key (Phase 2 PR 6a, P2-AC-01)

Written off-branch during the drill (the drill branch carried only the fake key); committed in
Phase 2 PR 7 as `docs/evidence/p2/p2-gitleaks-drill-log.md` together with the files listed under
"Evidence files". PKT is Asia/Karachi, UTC+5.

## Setup

| Item | Value |
|---|---|
| Date (UTC) | 2026-12-09, 22:40 to 22:44 for the local part and the push |
| Base | `main` at `417fb04` (docs: record the owner review of PR 5 in AI-USAGE) |
| Drill branch | `drill/p2-gitleaks` = `417fb04` + one commit `33f1c74` |
| Drill file | `drill-p2-gitleaks-fake-aws-key.txt` (3 comment lines + `aws_access_key_id = <fake>`) |
| Pull request | #16 "drill: fake AWS key must fail the secrets check (do not merge)" |
| Tools | Gitleaks 8.30.1 (pre-commit hook pinned by SHA; scanner image pinned by digest), pre-commit 4.7.0, git 2.43.0, all in WSL Ubuntu 24.04 |
| Gitleaks config | default rules (no `.gitleaks.toml`, no `.gitleaksignore`); always `--redact` |

## The fake key

Generated at run time in a shell variable, never printed, written only to the drill file:

```bash
while :; do
  KEY="AKIA$(head -c 10 /dev/urandom | base32)"      # 10 bytes -> exactly 16 base32 chars
  [[ $KEY =~ ^AKIA[A-Z2-7]{16}$ && $KEY != *EXAMPLE ]] && break
done
printf 'aws_access_key_id = %s\n' "$KEY" >> drill-p2-gitleaks-fake-aws-key.txt
```

- `AKIA` + 16 characters from `A-Z2-7` is what the rule `aws-access-token` matches.
- It does not end in `EXAMPLE` (the rule's allowlist for AWS's documented example keys).
- Gitleaks measured its entropy as 3.72 (the rule needs at least 3).
- It was issued by no one and belongs to no AWS account. Nothing to revoke.
- After each step, a check counted occurrences of the key in every saved output: **0 in all of
  them**. The commit email appears once in Gitleaks' verbose output; it is replaced by
  `<redacted for the public repository>` in the saved copy.

## Steps and results

| # | Command | Result |
|---|---|---|
| 1 | `git switch -c drill/p2-gitleaks 417fb04` | branch created |
| 2 | `git add drill-p2-gitleaks-fake-aws-key.txt`; `git commit -m "test: fake AWS access key for the Gitleaks drill (do not merge)"` | **blocked by the pre-commit hook**: `Detect hardcoded secrets...Failed`, exit 1, 1 finding `aws-access-token`, secret `REDACTED`; no commit made (HEAD stayed `417fb04`) |
| 3 | `SKIP=gitleaks git commit -m "<same message>"` | commit `33f1c74`; only the gitleaks hook shown as `Skipped`, every other hook ran (`Passed` or no files to check). **The only commit in the repository made with a skipped hook.** |
| 4 | `make scan-secrets` (Gitleaks over all local refs, as the full-history CI step) | **exit 2** (`make: *** [Makefile:115: scan-secrets] Error 1`), 214 commits scanned in 39.3 s, `leaks found: 1`, Finding and Secret `REDACTED`, file `drill-p2-gitleaks-fake-aws-key.txt` line 4, commit `33f1c74` |
| 5 | `git push -u origin drill/p2-gitleaks` | **accepted**: GitHub push protection did not block it (exit 0) |
| 6 | `gh pr create --base main --head drill/p2-gitleaks --title "drill: fake AWS key must fail the secrets check (do not merge)" --body-file pr-body.md` | PR #16 opened 22:43:55Z |
| 7 | CI `pr.yml` on PR #16, job `secrets` (run 48423321003) | **failure** in 18 s (22:44:03Z to 22:44:21Z). Step 3 "Gitleaks on the commits of this pull request": failure, 1 commit scanned, `leaks found: 1`, `aws-access-token`. Step 4 "Gitleaks on the full history": failure, 151 commits scanned, `leaks found: 1`. Reports added to the summary and uploaded. Public job log: key occurrences **0**, `REDACTED` 4 times. Other checks at 22:44:39Z: `lint`, `dockerfile`, `deps`, `iac` pass; `build`, `test` still running. `secrets` is required, so the merge is blocked: **P2-AC-01 pass** |
| 8 | Screenshots taken by the owner | `pr6a-drill-checks.png`, `pr6a-drill-secrets-log.png`, `pr6a-drill-secrets-log-2.png` in `docs/evidence/p2/`; the Email, Fingerprint and Link lines are cropped out. Taken on 2026-12-10 between about 03:53 and 04:02 PKT (about 22:53Z to 23:02Z, 2026-12-09), while PR #16 was still open |
| 9 | PR #16 closed without merging | about 04:05 PKT, 2026-12-10 (about 23:05Z, 2026-12-09) |
| 10 | Branch `drill/p2-gitleaks` deleted | on GitHub about 04:06 PKT, 2026-12-10 (about 23:06Z, 2026-12-09); locally with `git branch -D drill/p2-gitleaks` and `git fetch --prune` |
| 11 | `make scan-secrets` after the deletion | about 04:07 PKT, 2026-12-10 (about 23:07Z, 2026-12-09): 213 commits scanned, no leaks found (214 before, with the drill commit) |
| 12 | Next `pr` run on a pull request in CI | run 48434702978 (PR #17, INC-001 drill, 23:53:27Z): `secrets` **success** in 7 s (23:53:31Z to 23:53:38Z). See below |

## The first green `secrets` check after the drill

Run 48434702978 (PR #17, `pr` run #14) was the first green `secrets` check on a pull request after
the drill branch was deleted. It is the next `pr` run after the drill run 48423321003 (`pr` run #13):
no `pr` run started between the deletion (about 23:06Z) and 23:53:27Z
(`pr7-pr-run-times.txt`, section 2). The same run is red on `build` on purpose (INC-001, P2-AC-02);
its `secrets` job passed in 7 s. So the CI full-history scan turned green again once the branch was
gone, as described under "What remains after the branch is deleted".

## Why push protection let it through

Step 5 is a result, not a workaround: the push was made once, with no flags, and GitHub accepted
it. GitHub's AWS pattern for push protection is, as far as is known here, an access key id
**together with** its secret access key, so a lone key id like this one is not blocked at push
time (not checked against GitHub's pattern list; the observed result is what counts). Gitleaks flags the key id on its
own, so the CI gate is the layer that catches it. The secret-scanning alert list
(Security → Secret scanning) may still show an alert for it; it can be closed as "used in tests".

## What remains after the branch is deleted

- The commit `33f1c74` stays reachable on GitHub through the closed pull request's ref
  `refs/pull/16/head`, and its page and diff can still be opened from PR #16. GitHub does not
  delete pull-request refs, and the owner cannot remove them without asking GitHub Support.
- The key is fake, so this exposes nothing. If a **real** key had been pushed, deleting the branch
  would not be enough: the key must be revoked and rotated first (ADR 0015, "A real secret").
- Effect on the scans: `actions/checkout` with `fetch-depth: 0` and a normal `git clone` fetch
  branches and tags (`refs/heads/*`, `refs/tags/*`), not `refs/pull/*`. Once the branch is deleted,
  the full-history scan of `main` and of every other pull request no longer contains the commit
  and turns green again. Until then, every pull request fails `secrets`.
- Locally, the commit stays in the reflog and in any clone that fetched the branch until it is
  removed there too (`git branch -D drill/p2-gitleaks`, `git fetch --prune`). `make scan-secrets`
  scans local refs, so it stays red locally until then.

## Evidence files (for PR 7, `docs/evidence/p2/`)

| File | Content |
|---|---|
| `p2-gitleaks-drill-log.md` | this log |
| `p2-gitleaks-drill-pre-commit-blocked.txt` | output of step 2 (hook blocks the commit) |
| `p2-gitleaks-drill-commit-skip.txt` | output of step 3 (`SKIP=gitleaks`, one commit) |
| `p2-gitleaks-drill-make-scan-secrets.txt` | output of step 4 (exit non-zero, key `REDACTED`, email redacted) |
| `pr6a-drill-checks.png` | owner: PR #16 checks list with the red `secrets` job |
| `pr6a-drill-secrets-log.png` | owner: `secrets` job log with the finding (`REDACTED`) |
| `pr6a-drill-secrets-log-2.png` | owner: second screenshot of the `secrets` job log |

The owner cropped the Email, Fingerprint and Link lines out of the screenshots.
