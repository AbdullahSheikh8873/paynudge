# 0019. The prod environment: one public subnet, one EC2 instance, no NAT Gateway

- Status: Accepted
- Date: 2026-12-12

## Context
Phase 3 task 2 of the spec lists the AWS resources of the one environment: a VPC with one public
subnet, a security group, an EC2 `t3.small` with an encrypted 30 GB gp3 root volume and IMDSv2,
an instance profile, an Elastic IP, three ECR repositories, a backup bucket, SES identities and
the Phase 0 tags. The whole project has a budget of about 20 USD (NFR-10, spec Section 11), the
region is `ap-southeast-1` only (ADR 0018), and a NAT Gateway, a load balancer, RDS, EKS or
Fargate are excluded (CLAUDE.md rule 11). `terraform apply` must create the environment and
`terraform destroy` must remove it, leaving only the bootstrap (P3-AC-02). The agent writes the
code; the owner runs every `plan`, `apply` and `destroy` (CLAUDE.md rules 2 and 3).

## Options considered
1. **Public subnet, the instance directly on the internet behind a security group** — no NAT
   Gateway or load balancer; Caddy terminates TLS on the instance. One moving part.
2. **Private subnet with a NAT Gateway** — the usual production layout; but a NAT Gateway costs
   about 0.06 USD an hour in Singapore plus data processing, so about 43 USD a month on its own:
   twice the whole budget.
3. **Private subnet with VPC endpoints instead of NAT** (ECR, S3, SSM, SES) — no NAT, but each
   interface endpoint costs about 0.013 USD an hour per AZ, so five of them cost more than the
   instance, and the instance would still need the internet for packages and Let's Encrypt.
4. **Load balancer in front of the instance** — excluded by rule 11 (about 20 USD a month).

## Decision
Option 1, in `infra/terraform/envs/prod`, one file per concern.

- **Network.** VPC `10.0.0.0/16`, one subnet `10.0.1.0/24` in the first available AZ, an internet
  gateway, one route table with `0.0.0.0/0` to it. **No NAT Gateway, no private subnet, no VPC
  endpoints.** The subnet does not assign public IPs at launch; the instance's only public address
  is the Elastic IP. The VPC's default security group is emptied, so nothing attached to it by
  mistake can talk to anything.
- **Security group.** Inbound 80 and 443 from `0.0.0.0/0` (a public website; Let's Encrypt
  validates over port 80); inbound 22 from `var.ssh_allowed_cidr` only, which must be a single
  IPv4 `/32` (validated in the variable); all outbound. Each rule is its own
  `aws_vpc_security_group_*_rule` resource with a description. No database, Redis or metrics port.
- **Instance.** `t3.small`, written as a local rather than a variable, so a bigger and more
  expensive type needs a reviewed code change. Amazon Linux 2023 (SSM agent preinstalled, the
  spec's first choice), x86_64, pinned to release `2023.12.20261204` with kernel 6.18 by exact
  AMI name pattern; only AWS's build suffix is a wildcard (`docs/versions.md`). The kernel 6.18
  image was picked because it is the newest kernel line that AL2023 publishes as an AMI (6.1 and
  6.12 are also published). `lifecycle { ignore_changes = [ami] }`: a newer build of the pinned
  image must never replace the instance by itself, because a replacement deletes the root volume
  and the PostgreSQL data on it. Moving to a new AMI is a deliberate pin change plus
  `terraform apply -replace=aws_instance.app` after a backup.
  - Root volume 30 GB gp3, encrypted with the AWS managed key `aws/ebs` (free), deleted with the
    instance; the database's safety net is the backup bucket.
  - IMDSv2 required, hop limit 1: only the host reaches the metadata service, not the containers.
    **Changed to 2 on 2026-12-17 by [ADR 0020](0020-github-oidc-role-and-ses-from-containers.md)**:
    the `api` and `worker` containers need the instance role to send email.
  - CPU credits `standard`, not the T3 default `unlimited`: when credits run out the instance
    slows down instead of adding surplus-credit charges to the bill.
  - Detailed monitoring off (basic metrics are free). No user data: Ansible configures the host
    in Phase 4.
  - SSH key pair from `var.ssh_public_key` (one line, ed25519, validated). The private key is
    created with `ssh-keygen` in WSL and stays in `~/.ssh`; it never enters the repository, the
    state or Terraform.
- **Elastic IP** associated with the instance, so the address (and the Phase 4 hostname
  `paynudge-<ip-with-dashes>.sslip.io`) survives stop and start.
- **Instance role** (through an instance profile, no static key): AWS managed
  `AmazonSSMManagedInstanceCore` and `AmazonEC2ContainerRegistryReadOnly`, plus one inline
  policy: `ssm:GetParameter`, `GetParameters` and `GetParametersByPath` on
  `/paynudge/prod` and `/paynudge/prod/*` only, and `s3:PutObject` on the backup bucket's objects
  only (no read, list or delete). The spec says `/paynudge/*`; the owner approved the narrower
  `/paynudge/prod/*`, which is exactly where spec task 3 puts the secrets. SecureString
  parameters use the AWS managed key `aws/ssm`, so no `kms:Decrypt` statement is needed.
- **ECR.** `paynudge/api`, `paynudge/web`, `paynudge/worker`: immutable tags, scan on push (basic
  scanning, free), AES-256 encryption, and a lifecycle policy that keeps the last 20 images.
- **Backup bucket** `paynudge-backups-<account ID>` (the ID read at plan time, never written):
  versioning, SSE-S3, all four Block Public Access settings, `BucketOwnerEnforced`, a TLS-only
  policy, and a lifecycle rule: every object expires 30 days after upload, a noncurrent version 7
  days after it was replaced or deleted, unfinished multipart uploads after one day, and leftover
  delete markers are removed.
- **SES.** One `aws_sesv2_email_identity` per address in `var.ses_email_identities` (sender and
  the owner's test recipients); the account stays in the SES sandbox. SMTP credentials are not
  created by Terraform: the owner puts them into SSM with the CLI (spec task 3).
- **Owner values are variables with no default:** `ssh_allowed_cidr`, `ssh_public_key`,
  `ses_email_identities`. They go in `terraform.tfvars`, which Git ignores;
  `terraform.tfvars.example` has `CHANGE_ME` placeholders. None of them is a secret, but an IP
  address and email addresses are personal data and stay out of the repository.
- **Tags.** The Phase 0 set through `default_tags`, moved into `local.common_tags` so it can also
  be set explicitly on the root volume (`default_tags` does not reach it in every provider
  version). Resources also get a `Name` tag for the console; the four mandatory tags are
  unchanged.

### `force_destroy` and `force_delete` (approved trade-off)
The backup bucket has `force_destroy = true` and the three ECR repositories `force_delete =
true`. Without them `terraform destroy` stops with an error as soon as the bucket holds one dump
or a repository holds one image, so the environment could not be removed with one command
(P3-AC-02). **The price: a destroy also deletes every database backup and every image, with no
confirmation beyond Terraform's own "yes".** Images can be rebuilt from any commit (every tag is
a git SHA); backups cannot. The runbook therefore says to copy any dump worth keeping before a
destroy. The state bucket in the bootstrap keeps `force_destroy = false` (ADR 0018): losing state
is worse than an extra manual step.

### Trivy findings (P3-AC-04)
`make scan-config` reports no HIGH or CRITICAL finding. Three checks are ignored inline, on one
resource each, and each was shown to fire when its ignore line is removed (evidence
`docs/evidence/p3/pr2-local-checks.txt`):

| Check | Severity | Resource | Why it is accepted |
|---|---|---|---|
| AWS-0132 | HIGH | backup bucket encryption | SSE-S3, not a customer managed KMS key (1 USD a month, 5% of the budget); same reasoning as ADR 0018. Access is limited by IAM (upload only), Block Public Access and the TLS-only policy |
| AWS-0104 | CRITICAL | the one egress rule | All outbound, as the spec asks: ECR, SSM, S3, SES, package repositories and Let's Encrypt are reached over public endpoints (VPC endpoints cost money). An allow-list of IP ranges would break whenever a range changes |
| AWS-0178 | MEDIUM | the VPC | No flow logs: CloudWatch Logs ingestion or a second bucket costs money for a one-instance project; the security group is the control |

Reported and not ignored: AWS-0089 (LOW, backup bucket access logging off, as for the state
bucket) and AWS-0033 (LOW, three ECR repositories use AES-256, not KMS).

The plan approved before coding also listed AWS-0107 for the 80/443 rules. In Trivy 0.77,
AWS-0107 flags only SSH and RDP open to the world: the web rules do not trigger it, and an
ignore that hides nothing would only mislead, so none was added. The check does fail (HIGH) when
the SSH rule is opened to `0.0.0.0/0`, so P3-AC-05 is also guarded by the `iac` CI job.

## Consequences
- **Monthly cost in `ap-southeast-1`** (730 hours; prices to be confirmed in the AWS Pricing
  Calculator, see `docs/versions.md`):

  | Item | Running 24/7 | Instance stopped |
  |---|---|---|
  | EC2 `t3.small` (0.0264 USD/hour) | about 19.27 USD | 0 |
  | EBS 30 GB gp3 (0.096 USD/GB-month) | about 2.88 USD | about 2.88 USD |
  | Elastic IP, billed as a public IPv4 address (0.005 USD/hour) | about 3.65 USD | about 3.65 USD |
  | ECR storage (about 1 to 2 GB at 0.10 USD/GB-month) | about 0.10 to 0.20 USD | the same |
  | VPC, subnet, internet gateway, route table, security group, IAM, key pair, SES identities | 0 | 0 |
  | S3 backups (a few MB) | under 0.01 USD | the same |
  | **Total** | **about 26 USD** | **about 6.5 to 7 USD** |

  **While the instance is stopped the environment still costs about 6 to 7 USD a month**: the
  Elastic IP, the disk and the ECR images are billed whether or not the instance runs. Stopping
  the instance saves the 19 USD of compute, not the rest; only `terraform destroy` brings the
  bill to zero. About 10 days with the instance stopped overnight cost about 5 to 6 USD, inside
  the budget. This is higher than the spec's estimate (about 23 USD a month), which used a
  cheaper region's prices. Data transfer out to the internet is free for the first 100 GB a
  month.
- The instance is reachable from the internet on 80 and 443 directly; there is no WAF or load
  balancer in front of it. Caddy, the security group and the application's own rate limits are
  the defences.
- The database lives on the root volume: replacing or terminating the instance loses it. The AMI
  `ignore_changes`, the nightly backups (Phase 4) and the runbook's "backup before replace" step
  are the mitigations.
- When the owner's home IP changes, SSH stops working until `terraform.tfvars` is updated and the
  plan applied; Session Manager keeps working meanwhile, since it needs no inbound port.
- Creating the SES identities sends a verification email to each address; after a destroy and a
  new apply they must be verified again.
- The plan shows the owner's IP and email addresses. When `terraform.yml` posts the plan as a pull
  request comment (P3-AC-07, a later PR), these values must be kept out of the public comment
  (for example, given to CI as GitHub variables and marked sensitive, or the plan redacted).
- The Phase 3 OIDC role for GitHub Actions (spec task 1) is not in this PR. The spec puts it in
  the bootstrap but limits its `ssm:SendCommand` to this instance, which lives here; how to scope
  it is decided in that PR. Decided on 2026-12-17 in
  [ADR 0020](0020-github-oidc-role-and-ses-from-containers.md), which also adds `ses:SendEmail` to
  the instance role.
