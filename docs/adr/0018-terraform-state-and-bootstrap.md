# 0018. Terraform state in S3 with a native lock file, created by a separate bootstrap

- Status: Accepted
- Date: 2026-12-11

## Context
Phase 3 describes the AWS environment in Terraform (spec Section 6, Phase 3). Terraform keeps a
state file that maps the code to real resources; whoever runs `plan` or `apply` needs the same,
current copy, and two runs must never write it at once. The state lists resource IDs and ARNs,
which contain the account ID, so it must not be committed (CLAUDE.md rule 4). The budget is about
20 USD for the whole project (NFR-10), the region was fixed in Phase 0, and the owner's AWS user
already has no access keys (P0-AC-03). The agent writes code only; the owner runs every command
that changes AWS (CLAUDE.md rules 2 and 3).

## Options considered
1. **Local state on the owner's laptop** — no AWS resource needed; but it is lost with the
   laptop, CI cannot plan against it (spec task 4, P3-AC-07), and there is no locking or history.
2. **S3 backend with a DynamoDB lock table** — the long-standing pattern; but it adds a second
   service and table to create, pay for and destroy, and Terraform has deprecated the DynamoDB
   arguments of the S3 backend since 1.11.
3. **S3 backend with S3's native lock file (`use_lockfile = true`)** — added in Terraform 1.10:
   Terraform writes `<key>.tflock` next to the state with a conditional write, so a second run
   fails to get the lock. One bucket, no table.
4. **HCP Terraform (Terraform Cloud)** — managed state and locking; but another account, another
   place for credentials, and outside the tools of the spec.

For the bucket itself: create it **by hand** in the console (fast, but not reviewable code and
easy to misconfigure), **in the same root module** that uses it (impossible: the backend must
exist before `terraform init`, and a `destroy` of the environment would delete its own state), or
**in a separate bootstrap root module** with local state.

## Decision
Option 3, with the bucket created by a separate bootstrap root module.

- `infra/terraform/bootstrap` creates one S3 bucket: versioning on, SSE-S3 (AES-256) encryption,
  all four Block Public Access settings, ACLs disabled (`BucketOwnerEnforced`), and a bucket
  policy that denies any request without TLS (`aws:SecureTransport = false`). Its name is a
  variable (`paynudge-tfstate` by default) plus the account ID, read at plan time with the
  `aws_caller_identity` data source, so no account ID is written in the repository.
- The bootstrap keeps its own state **locally** and it is **not committed**: it contains the
  account ID. The owner keeps a copy outside the repository; if it is lost, the bucket can be
  imported back (`docs/runbooks/terraform-bootstrap.md`).
- Every environment (`infra/terraform/envs/<name>`) uses `backend "s3"` with
  `use_lockfile = true`, `encrypt = true` and one state key per environment. The bucket name is
  given at `terraform init` with `-backend-config`, taken from the bootstrap's output.
- **Region `ap-southeast-1` (Singapore) everywhere**, written in the provider and backend blocks,
  not taken from a variable. It was chosen in Phase 0 at the instructor's request
  (`docs/versions.md`); every service the spec needs (EC2, ECR, S3, SSM, SES) is offered there,
  and one region keeps the bill and the Tag Editor check of P3-AC-02 in one place.
- **No long-lived AWS keys.** Terraform reads credentials from the environment only: on the
  owner's machine `AWS_PROFILE` after `aws login` (or `aws sso login`), which gives short-lived
  credentials; in CI, later in Phase 3, a role assumed through GitHub OIDC (P3-AC-01). No provider
  block names a key file or a profile. A static access key never expires and is the usual way an
  AWS account leaks; there is nothing to leak if none exists.
- The environment root is `infra/terraform/envs/prod` (state key `envs/prod/terraform.tfstate`),
  as the spec names it; there is one environment.
- Every resource gets the mandatory tag set from Phase 0 through the provider's `default_tags`,
  keys exactly as recorded in `docs/versions.md`: `project = paynudge`, `env = prod`,
  `owner = abdullah-sheikh`, `managed-by = terraform`. No tag value holds an account ID or email.
- Versions: `required_version = ">= 1.17"`; the AWS provider `~> 6.75.0` (patch updates only),
  with the exact version and its hashes in a committed `.terraform.lock.hcl` per root module.
  `make tf-check` runs `terraform fmt -check` and `terraform validate` (after
  `init -backend=false`, so it never reaches AWS) with the Terraform CLI installed in WSL.

## Consequences
- The state survives the laptop, is versioned (an old version can be restored after a bad
  apply), encrypted at rest, and reachable by CI once the OIDC role exists. A second concurrent
  plan is refused by the lock (to be shown for P3-AC-03).
- The bucket costs a few cents at most: the state files are kilobytes.
- SSE-S3 instead of a customer managed KMS key: a KMS key costs 1 USD a month (5% of the budget)
  and would add key-policy work, for state that holds no application secret (secrets go into
  SSM Parameter Store with the CLI, never into Terraform, spec Phase 3 task 3). Trivy reports this
  as AWS-0132 (HIGH); it is ignored inline on that one resource with the reason (ADR 0015).
  Server access logging is off (Trivy AWS-0089, LOW, reported): it would need a second bucket,
  and CloudTrail's event history already records who changed the bucket.
- `force_destroy = false`: Terraform will not delete the bucket while it holds any state version.
  Removing it is a deliberate manual step, and only after every environment is destroyed
  (runbook). `make env-down` (later in Phase 3) never touches the bootstrap; P3-AC-02 expects the
  bootstrap to remain.
- The bootstrap is the one piece of the setup with local state; it is small and changes rarely.
- A second Terraform root has to repeat the provider block (with the tags) and the backend
  block; with one environment this duplication is accepted rather than adding a wrapper tool.
- PR 1 first created the root as `envs/dev`; before merging, the owner renamed it to `envs/prod`
  to match the spec (Phase 3 task 2) and the repository map in `CLAUDE.md`, and switched the tags
  to the Phase 0 set. Nothing had been applied, so no state had to move.
