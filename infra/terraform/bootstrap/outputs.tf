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
