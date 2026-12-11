# Bootstrap root module: creates the S3 bucket that holds the remote state of every other root
# module (ADR 0018). It keeps its own state locally, because the bucket does not exist before it
# runs. The owner applies it once by hand: docs/runbooks/terraform-bootstrap.md.
terraform {
  required_version = ">= 1.17"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      # Patch updates only; the exact version and its hashes are in .terraform.lock.hcl.
      version = "~> 6.75.0"
    }
  }
}
