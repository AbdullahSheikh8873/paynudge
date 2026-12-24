# 0028. Run on one EC2 instance with Docker Compose instead of EKS

- Status: Accepted
- Date: 2026-12-24 (written down for the submission; the decision comes from the spec, before Phase 1, and has
  been in use since Phase 4)

## Context
PayNudge needs a place to run in AWS. The production stack is small: Caddy, the web front end, the API, a
worker, a scheduler, PostgreSQL, Redis and a one-shot migrations container (ADR 0022). The limits:

- **Cost.** About 20 USD for the whole project (NFR-10).
- **Time.** 22 days for the application, the pipeline, the infrastructure and the documents, one person.
- **Size.** A demo with a handful of users. There is no load that needs more than one server.
- **Course scope.** Kubernetes starts in Week 19, after this Week 18 project. The spec lists EKS as out of
  scope (Section 2.3) and asks for this trade-off as an ADR (Section 2.4).

## Options considered
1. **One EC2 `t3.small` with Docker Compose**: about 26 USD a month if it never stops, 6 to 7 USD while stopped
   (estimates, ADR 0019). The same tool runs the stack locally and in production. One server, so no redundancy.
2. **Amazon EKS**: self-healing across machines, rolling updates and autoscaling. The control plane alone costs
   about 73 USD a month (0.10 USD an hour, spec Section 2.3), before the first node, and cannot be stopped to save
   money. The usual layout adds private subnets with a NAT Gateway (about 43 USD a month, ADR 0019) and a load
   balancer (about 20 USD a month). Manifests, ingress, IAM for pods and cluster upgrades would also have to be
   learned and built.
3. **Kubernetes on the one EC2 instance** (for example k3s): no control plane fee, but still one server, so all of the
   complexity and none of the availability. It would also take memory from a 2 GB instance.

## Decision
Option 1.

- **Cost:** the EKS control plane alone costs more than three times the whole budget every month.
- **Project size:** eight containers on one machine do not need a scheduler that spreads work over many.
- **No NAT Gateway:** one instance in a public subnet behind a security group reaches ECR, SSM, S3 and SES
  directly (ADR 0019).
- **Time:** the days saved went into the parts that are graded: security gates, OIDC, automatic deployment,
  rollback, backups and two incident drills.

Some of what Kubernetes gives is covered in a simpler way: health checks and restart policies in Compose, a
systemd unit that starts the stack after a reboot (ADR 0023), and a rollback to a recorded release (ADR 0025).

## Consequences
- **No high availability.** If the instance or its Availability Zone fails, the site is down until a person acts.
- **The database is on the same instance.** Losing the instance means restoring the last nightly backup, so up to
  24 hours of data can be lost (ADR 0024).
- **No rolling update.** A deployment replaces the containers in place. A healthy one can cause a few seconds of
  downtime, and a bad one takes the site down until the rollback: 143 seconds in INC-002.
- **Scaling means a bigger instance**, with downtime, not more copies.
- The images, health checks, SHA tags and the pipeline up to the push do not depend on Compose and could be reused. The
  Compose file, `deploy.sh` and the deploy job would be replaced.
- With real users, more time and more budget: EKS or ECS across several Availability Zones, a managed database
  (RDS Multi-AZ) and a load balancer. A local Kubernetes demo was a stretch goal of the spec and was not built.
