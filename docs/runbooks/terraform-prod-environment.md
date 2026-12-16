# Runbook: create, operate and destroy the prod environment (`infra/terraform/envs/prod`)

> **The owner runs every command in this runbook, by hand, in WSL.** The AI agent never runs
> `terraform apply`, `terraform destroy` or any `aws` command that changes state (CLAUDE.md rules
> 2 and 3); it only writes the code and this runbook.

Why it is built this way: [ADR 0019](../adr/0019-prod-environment.md) (environment) and
[ADR 0018](../adr/0018-terraform-state-and-bootstrap.md) (state). The state bucket must already
exist: [terraform-bootstrap.md](terraform-bootstrap.md) steps 1 to 3.

Rules while following it:

- Region `ap-southeast-1` only. It is written in the code; do not override it.
- Never paste an account ID, ARN, IP address, email address, private key or profile name into
  this repository, an issue or a pull request. Redact command output before it becomes evidence
  (step 8).
- No access keys: sign in with `aws login` (or `aws sso login`).
- **Cost:** about 26 USD a month with the instance running, **about 6 to 7 USD a month while it is
  stopped** (Elastic IP, disk, ECR images). Stop the instance at the end of every working day
  (step 7). Only `terraform destroy` brings the cost to zero (step 10).

## 0. Before you start

```bash
cd ~/path/to/PayNudge          # the repository root, inside WSL
git switch main && git pull     # after the Phase 3 PR 2 merge
terraform version               # 1.17 or newer
make tf-check                   # fmt and validate, no AWS access
```

## 1. Create the SSH key pair (once)

An ed25519 key, made in WSL. **The private key stays in `~/.ssh` in WSL and never goes near the
repository**; only the public key (`.pub`, one line) goes into `terraform.tfvars`.

```bash
ssh-keygen -t ed25519 -a 100 -f ~/.ssh/paynudge-prod -C "paynudge-prod"
# enter a passphrase when asked (recommended)
chmod 600 ~/.ssh/paynudge-prod
cat ~/.ssh/paynudge-prod.pub    # one line starting with "ssh-ed25519 ": this goes into terraform.tfvars
```

- `~/.ssh/paynudge-prod` (no extension) is the **private** key. Never copy it into the repository,
  never paste it anywhere, never put it into `terraform.tfvars`. Git also ignores `*.pem` and
  `*.key`, and the `detect private key` pre-commit hook blocks a commit that contains one, but
  the rule is simply: it stays in `~/.ssh`.
- Keep the WSL `~/.ssh` directory out of the Windows checkout (`/mnt/d/...`); the key belongs to
  the Linux home directory, where `chmod 600` works.
- Lost the private key? Create a new pair, put the new `.pub` line into `terraform.tfvars`, plan
  and apply. The key pair is replaced; to get it onto a running instance, Ansible (Phase 4) or a
  Session Manager session (step 9) adds it to `~/.ssh/authorized_keys`, because AWS writes the key
  only at first boot.

## 2. Find your public IP as a /32

Port 22 is open only to this one address (P3-AC-05).

```bash
MYIP=$(curl -fsS https://checkip.amazonaws.com)    # AWS's own "what is my IP" service
echo "${MYIP}/32"                                   # for example 203.0.113.7/32
```

- It must be an IPv4 address followed by `/32` (exactly one address); the variable's validation
  rejects anything else, including `0.0.0.0/0`.
- Use the address of the network you will SSH from. A VPN changes it: check with the VPN in the
  state you will use.
- Do not commit it or paste it into an issue: it is personal data.

## 3. Fill in `terraform.tfvars` (Git ignores it)

```bash
cd infra/terraform/envs/prod
cp terraform.tfvars.example terraform.tfvars
${EDITOR:-nano} terraform.tfvars
```

| Variable | Value |
|---|---|
| `ssh_allowed_cidr` | the `x.x.x.x/32` from step 2 |
| `ssh_public_key` | the one line of `~/.ssh/paynudge-prod.pub` from step 1 |
| `ses_email_identities` | the sender address and your own test recipient addresses (SES sandbox) |

```bash
git status --short     # must NOT list terraform.tfvars (it matches *.tfvars in .gitignore)
grep -c CHANGE_ME terraform.tfvars   # must print 0
```

## 4. Sign in and check the pinned image exists (read-only)

```bash
aws login --profile <your-profile>          # never root
export AWS_PROFILE=<your-profile>
export AWS_REGION=ap-southeast-1
aws ec2 describe-images --owners amazon \
  --filters "Name=name,Values=al2023-ami-2023.12.20261204.*-kernel-6.18-x86_64" \
  --query 'Images[].[Name,CreationDate]' --output table
```

Expected: at least one row named `al2023-ami-2023.12.20261204.<n>-kernel-6.18-x86_64`. If the
table is empty, stop: the pin in `compute.tf` must be changed in a pull request first (the plan
would fail with "Your query returned no results").

## 5. Initialise, plan, read the plan, apply

```bash
cd infra/terraform/envs/prod
terraform init -reconfigure \
  -backend-config="bucket=$(terraform -chdir=../../bootstrap output -raw state_bucket_name)"
terraform plan -out=prod.tfplan
```

Read the plan before applying. Expected: **`Plan: 36 to add, 0 to change, 0 to destroy`** with two
SES addresses (34 plus one per address). Check:

| Resource | Check in the plan |
|---|---|
| every resource | region `ap-southeast-1` in ARNs and AZ; `tags_all` has exactly `project = "paynudge"`, `env = "prod"`, `owner = "abdullah-sheikh"`, `managed-by = "terraform"` (plus `Name`) |
| `aws_vpc.main`, `aws_subnet.public` | `10.0.0.0/16`, `10.0.1.0/24`, `map_public_ip_on_launch = false` |
| no `aws_nat_gateway` | **there must be none**, nor any load balancer or VPC endpoint |
| `aws_vpc_security_group_ingress_rule.web["http"]`, `["https"]` | ports 80 and 443, `cidr_ipv4 = "0.0.0.0/0"` |
| `aws_vpc_security_group_ingress_rule.ssh` | port 22, `cidr_ipv4` = **your /32**, nothing wider |
| `aws_vpc_security_group_egress_rule.all` | `ip_protocol = "-1"`, `0.0.0.0/0` |
| `aws_instance.app` | `instance_type = "t3.small"`, `http_tokens = "required"`, `http_put_response_hop_limit = 2`, `cpu_credits = "standard"`, root volume `gp3`, `30`, `encrypted = true` |
| `aws_eip.app`, `aws_eip_association.app` | one Elastic IP, associated with the instance |
| `aws_iam_role_policy.instance` | `ssm:GetParameter*` on `parameter/paynudge/prod` and `/paynudge/prod/*` only; `s3:PutObject` on the backup bucket only; `ses:SendEmail` on the SES identities only. On a first apply the whole policy shows as `(known after apply)`; check it afterwards (step 6) |
| `aws_ecr_repository.app` (3) | `paynudge/api`, `paynudge/web`, `paynudge/worker`; `IMMUTABLE`; `scan_on_push = true`; `force_delete = true` |
| `aws_s3_bucket.backups` | `paynudge-backups-<account ID>`, `force_destroy = true`; versioning, AES256, four Block Public Access settings, lifecycle `days = 30` |
| `aws_sesv2_email_identity.owner` | one per address |

Anything else (another region, a NAT Gateway, an SSH rule wider than /32, a resource to change or
destroy): stop and do not apply.

```bash
terraform apply prod.tfplan
rm prod.tfplan                     # a saved plan contains the account ID, the IP and the addresses
terraform output                   # instance ID, Elastic IP, hostname, ECR URLs, backup bucket
terraform plan                     # expected right after: "No changes."
```

If the last plan is not "No changes", note what it wants to change (for example tags on the root
volume) and report it; do not apply it blindly.

**Note:** AWS security group rule descriptions only allow ``a-zA-Z0-9. _-:/()#,@[]+=&;{}!$*`` (no apostrophes); anything else passes `terraform validate` and `plan` but fails at `apply` with `InvalidParameterValue`.

**Note:** once the Elastic IP is associated, AWS reports `associate_public_ip_address = true` on the instance, so setting it to `false` in `compute.tf` makes every later plan replace the instance (and delete its disk).
The argument is therefore left out; the subnet's `map_public_ip_on_launch = false` is what prevents an automatic public IP. If a plan ever says `aws_instance.app must be replaced` and you did not ask for it, do not apply.

## 6. After the first apply

1. **SES:** each address in `ses_email_identities` receives an email from Amazon Web Services
   with a verification link. Click every link within 24 hours. Check (read-only):
   `aws sesv2 list-email-identities --query 'EmailIdentities[].[IdentityName,VerificationStatus]' --output table`
   until each shows `SUCCESS`.
2. **SSM:** after a few minutes the instance appears as managed (read-only):
   `aws ssm describe-instance-information --query 'InstanceInformationList[].[InstanceId,PingStatus]' --output table`
   shows `Online`.
3. **SSH test** (from the IP in `terraform.tfvars`):
   `ssh -i ~/.ssh/paynudge-prod ec2-user@$(terraform output -raw elastic_ip)`
4. **Instance role and metadata** (read-only; email from the containers needs both, ADR 0020):

   ```bash
   aws iam get-role-policy --role-name paynudge-prod-instance --policy-name paynudge-prod-instance \
     --query 'PolicyDocument.Statement[].[Sid,Action]' --output json
   aws ec2 describe-instances --instance-ids "$(terraform output -raw instance_id)" \
     --query 'Reservations[0].Instances[0].MetadataOptions.[HttpTokens,HttpPutResponseHopLimit]' --output text
   ```

   Expected: a statement `SendEmailFromVerifiedIdentities` with `ses:SendEmail`, and `required 2`.
5. **Stop the instance** if you are done for the day (step 7).

## 7. Every working day: stop and start

```bash
ID=$(terraform -chdir=infra/terraform/envs/prod output -raw instance_id)
aws ec2 stop-instances --instance-ids "$ID"     # end of the day
aws ec2 start-instances --instance-ids "$ID"    # next morning
```

The Elastic IP stays the same. While stopped, the Elastic IP, the 30 GB disk and the ECR images
are still billed (about 6 to 7 USD a month in total).

## 8. Evidence for Phase 3 (save in `docs/evidence/p3/`, redacted)

- **P3-AC-05 (port 22 only from your IP):** a console screenshot of the security group's inbound
  rules with your IP blurred to its first two octets, or:

  ```bash
  SG=$(aws ec2 describe-instances --instance-ids "$ID" --query 'Reservations[0].Instances[0].SecurityGroups[0].GroupId' --output text)
  aws ec2 describe-security-group-rules --filters Name=group-id,Values="$SG" \
    --query 'SecurityGroupRules[].[IsEgress,IpProtocol,FromPort,ToPort,CidrIpv4,Description]' --output table \
    | sed -E 's/([0-9]+\.[0-9]+)\.[0-9]+\.[0-9]+\/32/\1.x.x\/32/' > docs/evidence/p3/pr2-security-group-rules.txt
  ```

- **P3-AC-03 (lock):** in two terminals in `envs/prod`, start `terraform plan` in the first and,
  while it runs, `terraform plan` in the second. The second must stop with
  `Error acquiring the state lock`. Save the second terminal's output, account ID replaced.
- **P3-AC-02 (Tag Editor):** Resource Groups & Tag Editor, region `ap-southeast-1`, tag
  `project = paynudge`: a screenshot after apply (environment plus bootstrap), and one after a
  destroy (bootstrap only). See step 10 before you destroy.
- Replace account IDs before saving any output:
  `sed -E 's/[0-9]{12}/<account-id>/g'`, then `grep -nE '[0-9]{12}' <file> || echo "no account ID left"`.

## 9. When your home IP changes

Symptom: `ssh` times out (the security group drops your new address).

```bash
NEWIP=$(curl -fsS https://checkip.amazonaws.com); echo "${NEWIP}/32"
cd infra/terraform/envs/prod
${EDITOR:-nano} terraform.tfvars         # set ssh_allowed_cidr = "<new ip>/32"
terraform plan -out=prod.tfplan          # expected: only aws_vpc_security_group_ingress_rule.ssh changes
terraform apply prod.tfplan && rm prod.tfplan
```

If the plan wants to change anything other than the SSH rule, stop and do not apply.

**Fallback without SSH: SSM Session Manager.** It needs no inbound port and no key, only the
instance role (already attached) and your AWS sign-in:

- Console: **EC2 → Instances → select `paynudge-prod-app` → Connect → Session Manager → Connect**.
- CLI: `aws ssm start-session --target "$ID"` (needs AWS's Session Manager plugin installed in
  WSL; the console needs nothing).

The instance must be running. Use the session to work on the server until SSH is fixed; do not
open port 22 wider as a shortcut.

## 10. Replace the instance deliberately (new AMI) or destroy the environment

**The database lives on the instance's root volume.** Replacing or destroying the instance deletes
it. Take a backup first (`backup.sh` from Phase 4) and copy it off AWS if it matters.

Moving to a new AMI: change `ami_name_pattern` in `compute.tf` in a pull request (and the row in
`docs/versions.md`), merge, then:

```bash
terraform plan -replace=aws_instance.app -out=prod.tfplan    # 1 to add, 1 to destroy (+ EIP association)
terraform apply prod.tfplan && rm prod.tfplan
```

**Destroy** (spec Section 11.2: only after the project is graded, or briefly to show P3-AC-02):

1. **Copy any backup you want to keep**: the bucket has `force_destroy = true` and every dump is
   deleted with it (ADR 0019). For example
   `aws s3 cp "s3://$(terraform output -raw backup_bucket_name)/" ~/paynudge-backups/ --recursive`.
2. The ECR images are deleted too (`force_delete = true`); they can be rebuilt from any commit.
3. Destroy:

   ```bash
   cd infra/terraform/envs/prod
   terraform plan -destroy -out=destroy.tfplan     # expected: 0 to add, 0 to change, 36 to destroy (34 + one per SES address)
   terraform apply destroy.tfplan && rm destroy.tfplan
   ```

4. Check: Tag Editor, region `ap-southeast-1`, tag `project = paynudge`: only the bootstrap's state
   bucket is left (its OIDC provider and role are global, so they show only when the Tag Editor
   searches all regions). A terminated instance can stay in the list for about an hour. EC2 →
   Elastic IPs: none left (an unattached Elastic IP is still billed).
5. A new `apply` later recreates everything with a **new Elastic IP** (a new hostname) and sends
   the SES verification emails again. Follow steps 5 and 6. Parameters in SSM Parameter Store are not
   managed by Terraform: a destroy leaves them, so delete them by hand at the end of the project.

**Sign in again (`aws login`) right before a destroy or an apply.** In the first apply the login
expired while Terraform was saving the state, and it had to be repaired by hand.
