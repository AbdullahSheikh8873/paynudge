# Outputs are read with `terraform output` by the owner (and later by Ansible and the workflows).
# Several contain the account ID (ECR URLs, bucket name): they live in the state in S3 and must not
# be pasted into the repository without redaction (runbook).

output "instance_id" {
  description = "ID of the application server, for SSM Session Manager and stop/start."
  value       = aws_instance.app.id
}

output "elastic_ip" {
  description = "The server's fixed public IPv4 address."
  value       = aws_eip.app.public_ip
}

output "site_hostname" {
  description = "Hostname for Caddy and the browser in Phase 4 (sslip.io resolves it to the Elastic IP)."
  value       = "paynudge-${replace(aws_eip.app.public_ip, ".", "-")}.sslip.io"
}

output "ami_name" {
  description = "Name of the Amazon Linux 2023 image the instance was launched from."
  value       = data.aws_ami.al2023.name
}

output "ecr_repository_urls" {
  description = "Push and pull URL of each ECR repository, by image name."
  value       = { for name, repo in aws_ecr_repository.app : name => repo.repository_url }
}

output "backup_bucket_name" {
  description = "Name of the database backup bucket."
  value       = aws_s3_bucket.backups.id
}
