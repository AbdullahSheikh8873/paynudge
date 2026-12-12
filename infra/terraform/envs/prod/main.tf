# The production environment (spec Phase 3 task 2, ADR 0019): one VPC with one public subnet and
# no NAT Gateway, one EC2 instance with an Elastic IP, its IAM role, three ECR repositories, the
# database backup bucket and the SES identities. Resources are split by concern into network.tf,
# security_group.tf, iam.tf, compute.tf, ecr.tf, backups.tf and ses.tf.

# The account ID is read from the caller's credentials at plan time, so it is never written into
# this repository (ADR 0018).
data "aws_caller_identity" "current" {}

locals {
  name       = "paynudge-prod"
  account_id = data.aws_caller_identity.current.account_id
  region     = "ap-southeast-1"
}
