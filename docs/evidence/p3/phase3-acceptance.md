# Phase 3 acceptance — AWS infrastructure with Terraform, criteria with the proof (in progress)

First checked on 2026-12-17 (branch `docs/p3-evidence`, PR #23); updated on 2026-12-22 on branch
`docs/p4-evidence`, after the OIDC role (#24), the release to ECR (#25) and the owner's destroy and
re-apply. **Phase 3 is not complete: 5 of 7 criteria pass, 2 are pending** (P3-AC-02 in part,
P3-AC-07). "Pass" means an evidence file for it is in the repository; "Pending" means that work or
proof is still missing. Files named below are in `docs/evidence/p3/` unless a path is given.
Run IDs are GitHub Actions runs of this repository
(`https://github.com/AbdullahSheikh8873/paynudge/actions/runs/<id>`).

The owner ran every Terraform command and took every screenshot. The AI agent ran no `terraform`
and no `aws` command for this document.

## Acceptance criteria (spec Section 6, Phase 3)

| ID | Criterion | Result | Evidence (files and runs) |
|---|---|---|---|
| P3-AC-01 | No AWS access keys exist in GitHub secrets; CI assumes a role through OIDC (trust policy shown in evidence) | **Pass** | `p3-actions-secrets.png`: the only repository secret is `AWS_ROLE_ARN` (a role name, not a key), and there are no environment secrets. `p3-release-push-log.png`: release run **50037159566** (#10) is `signed in as paynudge-github-actions/...` through OIDC. Trust policy: `infra/terraform/bootstrap/github_oidc.tf`, applied by the owner; `aud` must be `sts.amazonaws.com` and `sub` must be this repository's `main` branch, both compared exactly (ADR 0020) |
| P3-AC-02 | `terraform apply` creates the environment; `terraform destroy` removes it; the Tag Editor shows no leftover `project=paynudge` resources apart from bootstrap | **Pending** (one part) | Apply and destroy are shown: `p3-destroy-reapply-redacted.txt`, `36 destroyed`, then `36 added` (2026-12-17). Missing: a Tag Editor view taken **between** a destroy and the next apply. `p3-tag-editor.png` was taken with the environment running, so it does not show this. To be captured at the final teardown |
| P3-AC-03 | State is stored in S3, encrypted and versioned, and a second concurrent plan is blocked by the lock | **Pass** | `p3-state-lock.png`: a second `terraform plan` in `envs/prod` stops with `Error acquiring the state lock`; the lock was refused by S3 (`PutObject`, status 412, `PreconditionFailed`), which shows that the S3 backend and its lock file are in use. Encryption and versioning: `infra/terraform/bootstrap/main.tf` (AES256, versioning `Enabled`), applied by the owner; there is no console screenshot of these two settings (see "Known gaps") |
| P3-AC-04 | Trivy config reports no HIGH or CRITICAL misconfigurations, or each exception is justified in a comment | **Pass** | `pr2-local-checks.txt`: `make scan-config` reports 0 HIGH and 0 CRITICAL, and the negative tests show that each inline ignore in `envs/prod` hides a real finding. Every `#trivy:ignore` in `infra/terraform` has its reason in the comment above it (AWS-0132 twice, AWS-0104, AWS-0178; ADRs 0015, 0018 and 0019). The `iac` job was green on the last commit of PR #22: `pr` run **49822067252** |
| P3-AC-05 | Port 22 is reachable only from your IP; this is visible in the security group rules | **Pass** | `p3-sg-inbound.png`: three inbound rules; port 22 has one rule, `SSH from the owner IP only`, with its own source (covered, it is the owner's address), while 80 and 443 are open to `0.0.0.0/0`. The covered value must be a single address: `ssh_allowed_cidr` is validated as a `/32` (`infra/terraform/envs/prod/variables.tf`), and Trivy fails if the rule is opened to the world (`pr2-local-checks.txt`, negative test 2) |
| P3-AC-06 | Images are pushed to ECR with immutable, SHA-based tags | **Pass** | `p3-ecr-images.png`: `paynudge/api` holds one image, tagged with the full commit SHA `d4f02cf...`. `p3-release-push-steps.png` and `p3-release-push-log.png`: release run **50037159566** (#10), the three push jobs green, and the pushed image matches the scanned one. Immutable: `image_tag_mutability = "IMMUTABLE"` in `infra/terraform/envs/prod/ecr.tf`, for all three repositories |
| P3-AC-07 | A Terraform pull request shows the plan as a comment | **Pending** | `.github/workflows/terraform.yml` does not exist yet; the owner deferred it until after Phase 5 |

## Other evidence (no criterion of its own)

| Item | Result | Evidence |
|---|---|---|
| Resources carry the project tag (spec task 2, `default_tags`) | **Pass** | `p3-tag-editor.png`, taken by the owner in December 2026 after the re-apply: 13 resources in `ap-southeast-1` with `project` = `paynudge` (two buckets, two SES identities, and the EC2 and network resources). It shows the end of the list only; the ECR repositories are not in the visible part |
| SES identities verified (spec task 2) | **Pass** | `p3-ses-verified-1.png`, `p3-ses-verified-2.png`: the AWS page "You have successfully verified an email address", captured by the owner once for each of the two identities. The page does not name the address |

## First apply (redacted summary)

A summary written from the owner's account of the run, not a copy of the console output. It has no
IDs, IP addresses or email addresses.

```text
1. First terraform apply of envs/prod   35 of 36 resources created
2. The remaining resource, the SSH      failed: AWS rejected the rule's description
   security group rule
3. Fix                                  PR #22, merged
4. Apply of the SSH rule                the login token expired while Terraform saved the state;
                                        Terraform wrote errored.tfstate; the owner released the
                                        lock with force-unlock and pushed the state back with
                                        `terraform state push`
5. Final state                          36 resources applied; terraform plan: "No changes"
```

The cause, the allowed characters and the second fix in PR #22 are described in the notes of
step 5 of the runbook [`terraform-prod-environment.md`](../../runbooks/terraform-prod-environment.md).

## Spec "Evidence to capture"

| Spec item | Where |
|---|---|
| Plan comment | Pending (P3-AC-07) |
| `terraform destroy` output | `p3-destroy-reapply-redacted.txt` |
| ECR screenshot | `p3-ecr-images.png` |
| Security group screenshot | `p3-sg-inbound.png` |

Local check logs of the first two pull requests: `pr1-local-checks.txt`, `pr2-local-checks.txt`.

## Known gaps (honest list)

- **Encryption and versioning of the state bucket are shown by code, not by a screenshot.** The
  lock screenshot proves the S3 backend and the lock only. A console screenshot of the bucket's
  Properties tab, with the bucket name covered because it ends in the account ID, would close this.
- **The "No changes" plan and the first apply have no console log in the repository.** The summary
  above is the owner's report. The destroy and the second apply do have one
  (`p3-destroy-reapply-redacted.txt`).
- **The screenshots are redacted with solid black boxes:** the account ID, the SSH source address,
  the SES addresses, the lock's `Path` and `Who` lines, the visible start of the account ID in the
  two bucket names, and the user and computer name in the shell prompts. In the Tag Editor
  screenshot: the account ID, the bucket names and the SES identities.
- **Spec tasks still open:** `terraform.yml` (task 4), `terraform-docs` (task 5) and `make env-up` /
  `make env-down` (task 7). Done since the first version of this document: the OIDC provider and role
  (task 1), the secrets in SSM Parameter Store (task 3; `deploy.sh` reads three parameters,
  `../p4/p4-first-deploy-redacted.txt`) and the release to ECR (task 6).
