# The bucket name contains the account ID. It is passed to `terraform init` on the command line
# (runbook), never written into a file of this repository.
output "state_bucket_name" {
  description = "Name of the remote state bucket, for -backend-config=\"bucket=...\" in each environment."
  value       = aws_s3_bucket.state.id
}

output "state_bucket_region" {
  description = "Region of the remote state bucket."
  value       = aws_s3_bucket.state.region
}

# Contains the account ID: it goes into a GitHub Actions setting (Phase 3, release to ECR), never
# into a file of this repository.
output "github_actions_role_arn" {
  description = "ARN of the role that GitHub Actions assumes through OIDC."
  value       = aws_iam_role.github_actions.arn
}

# Contains the account ID too: it goes into a secret of the GitHub environment `prod` (Phase 5).
output "github_deploy_role_arn" {
  description = "ARN of the role that the GitHub Actions deploy job assumes through OIDC."
  value       = aws_iam_role.github_deploy.arn
}
