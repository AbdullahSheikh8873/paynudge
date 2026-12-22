# Runbook: the Terraform bootstrap (state bucket, GitHub OIDC role) and the first environment init

> **The owner runs every command in this runbook, by hand, in WSL.** The AI agent never runs
> `terraform apply`, `terraform destroy` or any `aws` command that changes state (CLAUDE.md rules
> 2 and 3); it only writes the code and this runbook.

Why it is built this way: [ADR 0018](../adr/0018-terraform-state-and-bootstrap.md) (the bucket) and
[ADR 0020](../adr/0020-github-oidc-role-and-ses-from-containers.md) (the OIDC role) and
[ADR 0026](../adr/0026-deploy-role-and-ssm-document.md) (the deploy role). Code:
`infra/terraform/bootstrap` (the bucket and the roles, local state) and `infra/terraform/envs/prod`
(the environment, state in that bucket).

The bucket was applied first, without the role. To add the role to an existing bootstrap, do steps 0
and 1 and then go to step 2b; to add the deploy role (Phase 5), go to step 2c.

Rules while following it:

- Region `ap-southeast-1` only. It is written in the code; do not override it.
- Never paste an account ID, ARN, access key or profile name into this repository, an issue or a
  pull request. Command output that contains them is redacted before it becomes evidence (step 5).
- No access keys: sign in with `aws login` (or `aws sso login`), which gives short-lived
  credentials. Terraform reads them from `AWS_PROFILE`.

## 0. Before you start

```bash
cd ~/path/to/PayNudge          # the repository root, inside WSL
git switch main && git pull     # after the Phase 3 PR 1 merge
terraform version               # must be 1.17 or newer (docs/versions.md)
aws --version                   # AWS CLI v2 with the `login` command
make tf-check                   # fmt and validate, no AWS access
```

Cost: one S3 bucket holding a few kilobytes of state, a few cents at most. The 20 USD budget
alert from Phase 0 stays on.

## 1. Sign in with short-lived credentials

```bash
aws login --profile <your-profile>          # opens the browser; sign in as your daily IAM identity, never root
# or, with IAM Identity Center:  aws sso login --profile <your-profile>
export AWS_PROFILE=<your-profile>
export AWS_REGION=ap-southeast-1
aws sts get-caller-identity --query Arn --output text   # read-only: check it is your daily identity
```

Do not copy the output of the last command anywhere in the repository: it contains the account ID.

## 2. Create the state bucket (bootstrap, local state)

```bash
cd infra/terraform/bootstrap
terraform init
terraform plan -out=bootstrap.tfplan
```

Read the plan before applying. Expected for a new bootstrap: **`Plan: 12 to add, 0 to change, 0 to
destroy`**: the six below, the three of step 2b and the three of step 2c.

| Resource | Check in the plan |
|---|---|
| `aws_s3_bucket.state` | `bucket = "paynudge-tfstate-<12-digit account ID>"`, `force_destroy = false`, `tags_all` has exactly `project = "paynudge"`, `env = "prod"`, `owner = "abdullah-sheikh"` and `managed-by = "terraform"` |
| `aws_s3_bucket_versioning.state` | `status = "Enabled"` |
| `aws_s3_bucket_server_side_encryption_configuration.state` | `sse_algorithm = "AES256"` |
| `aws_s3_bucket_public_access_block.state` | all four settings `true` |
| `aws_s3_bucket_ownership_controls.state` | `object_ownership = "BucketOwnerEnforced"` |
| `aws_s3_bucket_policy.state` | one `Deny` statement on `s3:*` when `aws:SecureTransport` is `false` |

Anything else (another region, a resource to change or destroy): stop and do not apply.

```bash
terraform apply bootstrap.tfplan
rm bootstrap.tfplan                                  # the plan file contains the account ID
terraform output -raw state_bucket_name; echo
```

The bootstrap state stays **local** in `infra/terraform/bootstrap/terraform.tfstate`. Git ignores
it (`*.tfstate`) and it must never be committed: it contains the account ID. Keep one copy outside
the repository, for example:

```bash
cp terraform.tfstate ~/paynudge-bootstrap.tfstate.backup
```

Read-only checks of the result:

```bash
BUCKET=$(terraform output -raw state_bucket_name)
aws s3api get-bucket-versioning --bucket "$BUCKET"             # "Status": "Enabled"
aws s3api get-bucket-encryption --bucket "$BUCKET"             # "SSEAlgorithm": "AES256"
aws s3api get-public-access-block --bucket "$BUCKET"           # four times true
aws s3api get-bucket-policy --bucket "$BUCKET" --query Policy --output text | jq .
```

## 2b. Add the GitHub OIDC role to an existing bootstrap

AWS allows one provider per URL in an account. Check first (read-only) that there is none for GitHub:

```bash
aws iam list-open-id-connect-providers --output text | grep -c token.actions.githubusercontent.com
```

Expected: `0`. If it prints `1`, stop: the existing provider must be imported, not created again.

```bash
cd infra/terraform/bootstrap
terraform init
terraform plan -out=bootstrap.tfplan
```

Expected: **`Plan: 3 to add, 0 to change, 0 to destroy`**, and one new output:

| Resource | Check in the plan |
|---|---|
| `aws_iam_openid_connect_provider.github` | `url = "https://token.actions.githubusercontent.com"`, `client_id_list = ["sts.amazonaws.com"]` |
| `aws_iam_role.github_actions` | `name = "paynudge-github-actions"`, `max_session_duration = 3600`. The trust policy may show as `(known after apply)`, because it contains the new provider's ARN |
| `aws_iam_role_policy.github_actions` | only `ecr:` actions, on `repository/paynudge/api`, `/web` and `/worker` (`GetAuthorizationToken` on `*`) |

Nothing about the state bucket may change. If it does, stop and do not apply.

```bash
terraform apply bootstrap.tfplan
rm bootstrap.tfplan
cp terraform.tfstate ~/paynudge-bootstrap.tfstate.backup
terraform plan                                         # expected: No changes
aws iam get-role --role-name paynudge-github-actions \
  --query 'Role.AssumeRolePolicyDocument.Statement[0].Condition' --output json
```

The last command (read-only) must show `StringEquals` with `aud` = `sts.amazonaws.com` and `sub` =
`repo:AbdullahSheikh8873@201005967/paynudge@1481386357:ref:refs/heads/main`.

## 2c. Add the deploy role and the SSM document (Phase 5 PR 2)

Why: [ADR 0026](../adr/0026-deploy-role-and-ssm-document.md). Sign in first (step 1). The plan changes
nothing, so it can be read on the pull request's branch before the merge:

```bash
cd infra/terraform/bootstrap
terraform init
terraform plan -out=bootstrap.tfplan
```

Expected: **`Plan: 3 to add, 0 to change, 0 to destroy`**, and one new output, `github_deploy_role_arn`:

| Resource | Check in the plan |
|---|---|
| `aws_ssm_document.deploy` | `name = "paynudge-deploy"`, `document_type = "Command"`; the only command is `/opt/paynudge/deploy.sh '{{ Release }}'`; `allowedPattern` is `^([0-9a-f]{40}\|previous)$` |
| `aws_iam_role.github_deploy` | `name = "paynudge-github-deploy"`; the trust policy has `sub` ending in `:environment:prod` **and** `ref` = `refs/heads/main` |
| `aws_iam_role_policy.github_deploy` | `ssm:SendCommand` only on `document/paynudge-deploy` and on instances with the tag `Name` = `paynudge-prod-app`; two read actions on `*` |

Anything else, above all a change to the state bucket or to `paynudge-github-actions`: stop and do not
apply.

```bash
terraform apply bootstrap.tfplan
rm bootstrap.tfplan
cp terraform.tfstate ~/paynudge-bootstrap.tfstate.backup
terraform plan                                         # expected: No changes
```

### Test the document (the instance must be running)

This uses your own identity. The role itself can only be tested by the deploy workflow (Phase 5 PR 3).

```bash
# Read-only: the server must be registered with Systems Manager.
aws ssm describe-instance-information \
  --filters Key=tag:Name,Values=paynudge-prod-app \
  --query 'InstanceInformationList[].[PingStatus,AgentVersion]' --output text      # Online

# Must be refused with InvalidParameters; nothing runs on the server.
aws ssm send-command --document-name paynudge-deploy \
  --targets Key=tag:Name,Values=paynudge-prod-app --parameters Release=latest

# Deploy the release that is already live, so nothing changes for a visitor.
SHA=CHANGE_ME                                          # the full SHA in /opt/paynudge/release.current
CMD="$(aws ssm send-command --document-name paynudge-deploy \
  --targets Key=tag:Name,Values=paynudge-prod-app --parameters "Release=$SHA" \
  --timeout-seconds 60 --query Command.CommandId --output text)"

# Read-only. Repeat until the first column is Success (about a minute).
aws ssm list-command-invocations --command-id "$CMD" --details \
  --query 'CommandInvocations[].[Status,CommandPlugins[0].Output]' --output text
```

Expected: one invocation, `Success`, ending in `deploy: release <SHA> is live`. No line at all means
that no instance matched the tag. `Failed`: read the output, then
[rollback.md](rollback.md) step 1.

## 3. Initialise the prod environment on the remote backend

```bash
cd ../envs/prod
terraform init -backend-config="bucket=$(terraform -chdir=../../bootstrap output -raw state_bucket_name)"
terraform plan
```

Expected: `Successfully configured the backend "s3"`, then **`No changes. Your infrastructure
matches the configuration.`** The bucket name is passed on the command line, so it is never
written into a committed file; Terraform keeps it in `envs/prod/.terraform/`, which Git ignores.
No state object is written to S3 until the first `apply` (key `envs/prod/terraform.tfstate`, lock
`envs/prod/terraform.tfstate.tflock`). Since Phase 3 PR 2 the module has resources: creating them
is in [terraform-prod-environment.md](terraform-prod-environment.md), which needs
`terraform.tfvars` first, so `terraform plan` here asks for its variables until then.

## 4. Check that nothing local is about to be committed

```bash
cd ../../../..                  # back to the repository root
git status --short              # must show no *.tfstate, *.tfplan or .terraform/ path
```

## 5. Evidence (optional for PR 1)

If you save command output as evidence in `docs/evidence/p3/`, replace the account ID first and
check that no 12-digit number is left:

```bash
terraform -chdir=infra/terraform/bootstrap show -no-color \
  | sed -E 's/[0-9]{12}/<account-id>/g' > docs/evidence/p3/pr1-bootstrap-show.txt
grep -nE '[0-9]{12}' docs/evidence/p3/pr1-bootstrap-show.txt || echo "no account ID left"
```

## If the bootstrap state is lost

The bucket keeps working; only Terraform's record of it is gone. Recreate the record by importing
each resource (the import ID is the bucket name for the first six), then check that `plan` shows no
changes:

```bash
cd infra/terraform/bootstrap
terraform init
BUCKET="paynudge-tfstate-<account-id>"        # type it in the shell, never in a file
for r in aws_s3_bucket aws_s3_bucket_versioning aws_s3_bucket_server_side_encryption_configuration \
         aws_s3_bucket_public_access_block aws_s3_bucket_ownership_controls aws_s3_bucket_policy; do
  terraform import "$r.state" "$BUCKET"
done
terraform import aws_iam_openid_connect_provider.github \
  "arn:aws:iam::<account-id>:oidc-provider/token.actions.githubusercontent.com"
terraform import aws_iam_role.github_actions paynudge-github-actions
terraform import aws_iam_role_policy.github_actions paynudge-github-actions:paynudge-github-actions
terraform import aws_ssm_document.deploy paynudge-deploy
terraform import aws_iam_role.github_deploy paynudge-github-deploy
terraform import aws_iam_role_policy.github_deploy paynudge-github-deploy:paynudge-github-deploy
terraform plan                                # expected: No changes
```

## Destroy

Order matters: **environments first, the bootstrap last.** Deleting the state bucket while an
environment still has resources would leave those resources running with no Terraform record of
them. During the project the bootstrap stays (P3-AC-02 expects it to remain); destroy it only when
the project is finished.

### Destroy an environment

```bash
cd infra/terraform/envs/prod
terraform plan -destroy          # read the list
terraform destroy                # type "yes" only if the list is what you expect
```

Since Phase 3 PR 2 `envs/prod` has resources; follow step 10 of
[terraform-prod-environment.md](terraform-prod-environment.md) (copy the backups first). The state
file in S3 is kept (and versioned).

### Destroy the bootstrap (end of the project only)

1. Destroy every environment first (above).
2. Empty the bucket, every version included. `force_destroy = false` makes Terraform refuse to
   delete a bucket that still holds objects, so this step is deliberate. In the console:
   **S3 → `paynudge-tfstate-…` → Empty**, type `permanently delete`, confirm. This deletes all
   state history and cannot be undone.
3. Destroy the bucket and its settings:

   ```bash
   cd infra/terraform/bootstrap
   terraform plan -destroy -out=destroy.tfplan     # expected: Plan: 0 to add, 0 to change, 12 to destroy
   terraform apply destroy.tfplan
   rm destroy.tfplan terraform.tfstate.backup ~/paynudge-bootstrap.tfstate.backup
   ```

4. Check: **Resource Groups & Tag Editor**, region `ap-southeast-1`, tag `project = paynudge`:
   no resources left.
