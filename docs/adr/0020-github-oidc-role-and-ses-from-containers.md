# 0020. A GitHub OIDC role for releases, and the instance role for email from containers

- Status: Accepted; the `ssm:SendCommand` plan is replaced by
  [ADR 0026](0026-deploy-role-and-ssm-document.md) (a separate deploy role)
- Date: 2026-12-17

## Context
Two callers need AWS permissions before the first deployment, and neither may hold a stored key
(NFR-05, SEC-05):

1. **The release workflow** must push images to ECR (P3-AC-06). ADR 0019 left open where its role
   lives and how to scope it.
2. **The `api` and `worker` containers** send email through the SES API with the EC2 instance role
   (ADR 0008). ADR 0008 expected `ses:SendEmail` on that role, but `envs/prod` was applied without it.
   ADR 0019 also set the metadata hop limit to 1, which stops any container on a Docker bridge
   network from getting the role's credentials. P4-AC-03 (a real email through SES) could not pass.

## Options considered
**Release workflow**
1. An IAM user's access key in GitHub secrets: simple, but long-lived, and forbidden by NFR-05.
2. **GitHub OIDC and an IAM role**: credentials that last an hour, and nothing to store or rotate.

**Email from containers**
1. SES SMTP password in SSM: needs an IAM user with a permanent key; already rejected in ADR 0008.
2. The host fetches role credentials and writes them into `.env`: they expire after some hours, so a
   timer would have to renew them and restart the containers.
3. Host networking for `api` and `worker`: keeps hop limit 1, but their ports (also `/metrics`) would
   open on the host, and only the security group would protect them.
4. **Hop limit 2**: one setting, and boto3 renews the credentials by itself.

## Decision
**The OIDC role is in the bootstrap** (`infra/terraform/bootstrap/github_oidc.tf`), as the spec says.
It survives a destroy of `envs/prod`, so the workflow's settings do not change with the environment.

- Trust policy: `aud` is `sts.amazonaws.com`, and `sub` is exactly
  `repo:AbdullahSheikh8873@201005967/paynudge@1481386357:ref:refs/heads/main`. No wildcard, so a pull
  request, another branch, a tag or a fork cannot assume the role.
- The numbers are the owner ID and the repository ID. GitHub puts them into the subject for every
  repository created since 2026-07-15 (this one is from 2026-12-02), so the older form
  `repo:<owner>/<repo>:ref:...`, still shown in many guides, would be refused. The prefix was read from
  GitHub's API, not typed from a guide. The IDs are public.
- Permissions: log in to ECR, push to `paynudge/api`, `paynudge/web` and `paynudge/worker`, and read
  an image back for the digest check of ADR 0016. Nothing else.
- **Not yet, on purpose:** the spec also lists `ssm:SendCommand`. That call runs commands as root on the
  server, so it is added in Phase 5 with the deploy job that uses it, together with the subject of the
  `prod` GitHub environment (a job in an environment has a different `sub`).

**The instance role gets `ses:SendEmail`** on the verified identities in `ses.tf` only, **and the
metadata hop limit becomes 2.** This replaces the "hop limit 1" line of ADR 0019. IMDSv2 stays
required.

## Consequences
- No AWS key exists in GitHub, on the server or in an email setting.
- **With hop limit 2, any container that can leave its Docker network can use the instance role**:
  pull from ECR, read `/paynudge/prod/*`, upload a backup, send email from the owner's addresses.
  `api` and `worker` already receive most of those secrets as environment variables. Phase 4 keeps
  PostgreSQL and Redis on an internal network, which has no route to the metadata service.
- Anyone who can push to `main` can publish images. `main` is protected: a pull request and all
  checks are required.
- Renaming or transferring the repository changes the subject, and the role then refuses the workflow
  until `github_subject_prefix` is updated.
- Cost: none. The OIDC provider, the role and the policies are free.
- With more time: a separate IAM role per container (ECS task roles do this), instead of one role for
  the whole server.
