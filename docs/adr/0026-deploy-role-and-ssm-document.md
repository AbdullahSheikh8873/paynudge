# 0026. A separate deploy role that can run one SSM document

- Status: Accepted
- Date: 2026-12-22

## Context
Phase 5 lets GitHub Actions deploy through Systems Manager Run Command, with no SSH and no stored key
(spec Phase 5 task 1, SEC-05). A command sent this way runs as root on the server. The spec gives
`ssm:SendCommand` to the existing role `paynudge-github-actions`, and ADR 0020 planned the same. That
role is used by the release jobs, which build and push images.

## Options considered
**Which role**
1. Add `ssm:SendCommand` to `paynudge-github-actions`, as the spec says: one role, but every job that
   can push an image could then also run commands on the server.
2. **A second role for the deploy job only**: one more IAM role (free), each with one task.

**What it may run**
1. AWS's own document `AWS-RunShellScript`: nothing to create, but it accepts any shell command, so the
   role would be root on the server.
2. **Our own document, `paynudge-deploy`**: it can only call `deploy.sh`, with a checked argument.

## Decision
Option 2 in both cases, in `infra/terraform/bootstrap/github_deploy.tf`.

- **Trust policy** of `paynudge-github-deploy`, three exact comparisons: `aud` is `sts.amazonaws.com`,
  `sub` is this repository's `environment:prod`, and `ref` is `refs/heads/main`. The subject of a job in
  an environment does not name the branch, so without `ref` a workflow on another branch could name the
  same environment and get the role.
- **Permissions**: `ssm:SendCommand` with the document `paynudge-deploy`, on instances whose `Name` tag
  is `paynudge-prod-app`; and reading command results, which AWS cannot limit to one resource.
- **The document** has one parameter, `Release`: a full 40-character git SHA or `previous`. Systems
  Manager refuses any other value, so no other text reaches the shell. `deploy.sh` checks it again.
- The run is stopped after 15 minutes. `deploy.sh` itself gives up earlier in the normal failure cases.
- `paynudge-github-actions` is not changed.

## Consequences
- A stolen token of the deploy job can only deploy a release that is already in ECR, or roll back. It
  cannot open a shell, read a secret or push an image.
- **This is a deliberate difference from the spec**, which names one role for both tasks.
- Anyone who can merge to `main` can deploy. `main` is protected, and there is no approval step on the
  `prod` environment (owner's decision, 2026-12-22).
- The role can read the output of every Run Command in the account and region. Only this project uses
  Run Command there, and `deploy.sh` prints no secret, account ID or address.
- The tag is part of the access rule: whoever can change the `Name` tag of an instance can make it a
  deploy target. Only the owner can.
- `deploy.sh` is still installed by Ansible. A change to it needs a playbook run before the pipeline
  uses it.
- Cost: none. IAM, SSM documents and Run Command on EC2 are free.
- With more time: also compare `job_workflow_ref`, so that only `deploy.yml` can take the role.
