# PayNudge

[![pr](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/pr.yml/badge.svg?event=pull_request)](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/pr.yml)
[![release](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/release.yml/badge.svg?branch=main&event=push)](https://github.com/AbdullahSheikh8873/paynudge/actions/workflows/release.yml?query=branch%3Amain)

PayNudge is a small invoicing web application for freelancers. They create clients and invoices, share a private
invoice link, and PayNudge sends polite reminder emails until the invoice is marked paid.
The application is small on purpose: this university project is about the engineering around it, from a pull
request to a running, backed-up site on AWS.

**Short on time?** [docs/SUBMISSION.md](docs/SUBMISSION.md) is a 3-minute path through the project, with the
live site and the video.

## Architecture

**What runs:** one server on AWS. Only Caddy is open to the internet.

```mermaid
flowchart LR
    user["User browser"]
    subgraph ec2["One EC2 server, Docker Compose"]
        caddy["Caddy<br/>HTTPS"]
        web["web<br/>Next.js"]
        api["api<br/>FastAPI"]
        jobs["scheduler<br/>and worker"]
        pg[("PostgreSQL")]
        redis[("Redis<br/>queue")]
    end
    ses["Amazon SES<br/>email"]
    s3["Amazon S3<br/>nightly backup"]

    user -->|HTTPS| caddy
    caddy --> web
    caddy -->|/api| api
    web --> api
    api --> pg
    api --> redis
    jobs --> pg
    jobs --> redis
    api --> ses
    jobs --> ses
    pg -->|backup.sh| s3
```

**How a release gets there:** no SSH, and no AWS key stored in GitHub.

```mermaid
flowchart LR
    pr["Pull request<br/>7 checks"]
    subgraph gh["GitHub Actions, on main"]
        rel["release.yml<br/>build, scan, SBOM"]
        dep["deploy.yml<br/>deploy, smoke test"]
    end
    subgraph aws["AWS, sign-in through OIDC"]
        ecr["Amazon ECR<br/>images by SHA"]
        ssm["Systems Manager<br/>one allowed command"]
        params["Parameter Store<br/>secrets"]
        server["EC2 server<br/>deploy.sh"]
    end

    pr -->|merge| rel
    rel -->|push| ecr
    rel --> dep
    dep -->|SHA| ssm
    ssm --> server
    ecr -->|images| server
    params -->|secrets| server
```

Terraform creates the AWS resources, and Ansible configures the server. The secret values are entered by hand, so they
are in neither.

## Measured results

Every number was measured on this project and links to its evidence.

| Measure | Result | Target |
|---|---|---|
| Pull-request pipeline, median of 15 runs | [2 min 05 s](docs/evidence/p2/phase2-acceptance.md) | under 10 min |
| Merge to live, scans and smoke test included | [4 min 12 s to 4 min 26 s](docs/evidence/p5/phase5-acceptance.md#measured-numbers) | under 15 min |
| Rollback from GitHub Actions, whole run | [57 s](docs/evidence/p5/p5-run-times.txt) | under 5 min |
| Drill INC-002: whole outage | [143 s](docs/incidents/INC-002-failed-release-rollback.md#time-to-recovery) | none set |
| Drill INC-002: rollback started to site back | [29 s](docs/incidents/INC-002-failed-release-rollback.md#time-to-recovery) | under 5 min |
| Database restore drill | [346 s](docs/evidence/p6/p6-restore-drill-redacted.txt) | timed once |
| Image sizes, unpacked: api, worker, web | [258, 258 and 261 MB](docs/evidence/p1/image-sizes.txt) | under 300 MB |
| API tests and line coverage | [288 tests, 99.78%](docs/evidence/p1/pr9-make-test-lint.txt) | at least 70% |

## DevOps tools and where they are used

| Tool | What it does here | Where |
|---|---|---|
| Docker, BuildKit | Multi-stage images, non-root users, base images pinned by digest | [`apps/`](apps) |
| Docker Compose | The whole stack locally and in production | [`deploy/local`](deploy/local), [`deploy/prod`](deploy/prod) |
| Caddy | Reverse proxy with automatic Let's Encrypt certificates | [`deploy/prod/Caddyfile`](deploy/prod/Caddyfile) |
| GitHub Actions | Pull-request checks, release, deployment, rollback | [`.github/workflows`](.github/workflows) |
| GitHub OIDC and AWS IAM | Sign-in to AWS with short-lived tokens; no AWS key is stored | [ADR 0020](docs/adr/0020-github-oidc-role-and-ses-from-containers.md), [ADR 0026](docs/adr/0026-deploy-role-and-ssm-document.md) |
| Gitleaks | Blocks secrets, before a commit and in CI | [`.pre-commit-config.yaml`](.pre-commit-config.yaml), [`pr.yml`](.github/workflows/pr.yml) |
| Trivy | Scans dependencies, images, Dockerfiles and Terraform | [`Makefile`](Makefile), [ADR 0015](docs/adr/0015-security-gates-and-failure-policy.md) |
| Syft and Grype | A software bill of materials per image, and a scan of it | [`release.yml`](.github/workflows/release.yml) |
| Hadolint, actionlint, ShellCheck | Lint for Dockerfiles, workflows and scripts | [`Makefile`](Makefile) |
| Dependabot | Weekly dependency updates, merged by hand | [`.github/dependabot.yml`](.github/dependabot.yml) |
| Terraform | Network, server, ECR, S3, SES and IAM; state in S3 with a lock | [`infra/terraform`](infra/terraform) |
| Ansible | Docker, hardening, systemd units, deploy and backup scripts | [`infra/ansible`](infra/ansible) |
| AWS Systems Manager | Runs the deployment without SSH; keeps the secrets | [ADR 0026](docs/adr/0026-deploy-role-and-ssm-document.md), [ADR 0027](docs/adr/0027-deploy-workflow-and-smoke-test.md) |
| systemd | Starts the stack on boot, runs the nightly backup | [`infra/ansible/roles`](infra/ansible/roles) |

Every version is pinned and listed in [docs/versions.md](docs/versions.md).

<details>
<summary>The course uses Azure: what replaced what</summary>

| Concept | Azure (syllabus) | AWS (this project) |
|---|---|---|
| Container registry | Azure Container Registry | Amazon ECR |
| CI/CD | Azure DevOps Pipelines | GitHub Actions |
| Compute | Azure VM, AKS | Amazon EC2 |
| Network | VNet, subnet, NSG | VPC, subnet, security group |
| Secrets | Azure Key Vault | SSM Parameter Store (SecureString) |
| Identity for CI | Workload identity federation | GitHub OIDC and an IAM role |
| Identity for the server | Managed identity | EC2 instance profile |
| Object storage | Azure Blob Storage | Amazon S3 |
| Email | SendGrid, Communication Services | Amazon SES |
| Cost control | Azure Cost Management | AWS Budgets |

</details>

## How a change reaches production

1. **Pull request.** Seven required checks: `lint`, `test`, `build`, `secrets`, `dockerfile`, `deps` and `iac`. No
   AWS access. A secret, or a critical vulnerability that has a fix, blocks the merge.
2. **Build and scan.** After the merge, `release.yml` builds the three images, tags them with the full commit SHA,
   scans them with Trivy and writes an SBOM for each.
3. **Push.** Only if all three pass, the same images that were scanned go to Amazon ECR. Tags cannot be overwritten.
4. **Deploy.** GitHub signs in with OIDC and may run one command on one server: `deploy.sh <SHA>`. It reads the
   secrets, pulls the images, runs the database migrations, starts the stack and waits until every container is healthy.
5. **Smoke test.** From outside, over HTTPS: the health page, a login and one authenticated request. If any step
   fails, the run turns red.
6. **Rollback.** Run the `deploy` workflow with `previous`. The server remembers the last healthy release, so no SHA
   is needed ([runbook](docs/runbooks/rollback.md)).

Secrets live only in SSM Parameter Store and GitHub's encrypted secrets, never in the repository.

## Evidence and documents

| What | Where |
|---|---|
| Acceptance tables | [Phase 1](docs/evidence/p1/phase1-acceptance.md) (application), [Phase 2](docs/evidence/p2/phase2-acceptance.md) (CI and security), [Phase 3](docs/evidence/p3/phase3-acceptance.md) (AWS, 5 of 7 pass, 2 open), [Phase 4](docs/evidence/p4/phase4-acceptance.md) (server), [Phase 5](docs/evidence/p5/phase5-acceptance.md) (deployment). Phase 6 has [evidence for the backup, the restore and the timer](docs/evidence/p6) |
| Incident reports | [INC-001](docs/incidents/INC-001-vulnerable-base-image.md): a vulnerable base image, stopped by the pipeline. [INC-002](docs/incidents/INC-002-failed-release-rollback.md): a release that could not start, rolled back |
| Architecture decisions | [All 28 ADRs](docs/adr). Good ones to start with: [one server instead of EKS](docs/adr/0028-one-ec2-instance-instead-of-eks.md), [no NAT Gateway](docs/adr/0019-prod-environment.md), [security gates](docs/adr/0015-security-gates-and-failure-policy.md), [rollback](docs/adr/0025-rollback-from-recorded-releases.md), [deploy role](docs/adr/0026-deploy-role-and-ssm-document.md) |
| Diagrams | [Sources of the two diagrams](docs/architecture), and how to view them |
| Runbooks | [All runbooks](docs/runbooks): [first deployment](docs/runbooks/first-deploy.md), [rollback](docs/runbooks/rollback.md), [restore](docs/runbooks/restore.md), [hardening and backup](docs/runbooks/server-hardening-backup.md), [AWS environment](docs/runbooks/terraform-prod-environment.md) |
| Reference | [How each part works, in detail](docs/REFERENCE.md), [specification](docs/PROJECT_SPEC.md) |
| Use of AI | [docs/AI-USAGE.md](docs/AI-USAGE.md): what was asked, accepted, rejected and checked |

## Run it locally

You need Linux or WSL Ubuntu with Docker, Docker Compose and GNU Make. No Python, Node.js or AWS account is needed.

```bash
git clone https://github.com/AbdullahSheikh8873/paynudge.git && cd paynudge
make up      # creates random local passwords, builds, starts, waits until healthy
make seed    # demo user demo@example.com with sample data
make e2e     # the whole flow: invoice, email, one reminder, no duplicate, paid
make test    # API tests with coverage, then the web tests
make down    # stops everything, keeps the database
```

Open <http://localhost:3000> and log in as `demo@example.com`; the password is `DEMO_PASSWORD` in
`deploy/local/.env`. Every email lands in Mailpit, <http://localhost:8025>. `make help` lists all commands.

To build your own copy on AWS, follow the runbooks in this order:
[bootstrap](docs/runbooks/terraform-bootstrap.md), [AWS environment](docs/runbooks/terraform-prod-environment.md),
[GitHub settings](docs/runbooks/github-settings.md), [first deployment](docs/runbooks/first-deploy.md).

## Cost

The budget is about 20 USD for the whole project, with a budget alert. The **estimate** is about 26 USD a month with the
server always on and 6 to 7 USD while it is stopped, because the disk and the IP address are still billed. It has not been
checked against the bill, and two of the prices are unconfirmed ([versions.md](docs/versions.md#prices-used-for-the-cost-estimate-not-verified)).
There is no NAT Gateway, load balancer, managed database or Kubernetes. `terraform destroy` removes the environment.

## Limitations

- **One server.** If it fails, the site is down. A deployment replaces the containers in place, so it can cause a few
  seconds of downtime, and a bad release takes the site down until the rollback (INC-002).
- **No domain of its own.** The site uses a free `sslip.io` name built from the server's IP address. The name changes
  if the address does.
- **No NAT Gateway, on purpose.** The server is in a public subnet to save about 43 USD a month (estimate). A firewall
  rule limits SSH to one address, and the databases are on an internal Docker network.
- **Email is in the SES sandbox.** It reaches verified addresses only, and test emails landed in spam.
- **CI never starts the production stack.** INC-002 passed every check for that reason.
- **A rollback cannot cross a database migration.**
- **Still open:** Terraform plans as pull-request comments, a check for leftover AWS resources after a destroy, the
  Phase 6 security review of the running images, and monitoring with alerts. The spec also asks for these, and they are
  not in the repository: a `terraform.yml` workflow with `tflint`, `terraform-docs` output, `make env-up` and `env-down`,
  k6 load tests, picture exports of the diagrams, a screen recording of a commit going live, separate ADRs for GitHub Actions
  over Azure DevOps, Redis over SQS, a PostgreSQL container over RDS, SSM over SSH, Caddy over nginx and the `sslip.io`
  name, and runbooks for "site is down", "emails are not being sent" and rotating a secret.

**What is next:** start the production stack in CI, test a release before it replaces the running one, watch the site
from outside, then a second server or Kubernetes with OpenTelemetry.

## Credits

Built by Abdullah Sheikh with AI assistance. Claude Code wrote much of the application code, the infrastructure code and
the documents from the owner's prompts. The owner made the decisions, merged every pull request, and ran every command that
changed AWS or the server. Details: [docs/AI-USAGE.md](docs/AI-USAGE.md). Licence: [MIT](LICENSE).
