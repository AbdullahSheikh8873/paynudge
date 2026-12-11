# Environment root module. Its state lives in the bootstrap bucket (ADR 0018). It has no resources
# yet; later Phase 3 pull requests add them.
terraform {
  required_version = ">= 1.17"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      # Patch updates only; the exact version and its hashes are in .terraform.lock.hcl.
      version = "~> 6.75.0"
    }
  }

  # Partial configuration: the bucket name contains the account ID, so it is given at init time
  # and never committed:
  #   terraform init -backend-config="bucket=$(terraform -chdir=../../bootstrap output -raw state_bucket_name)"
  # Locking uses a lock file next to the state in S3 (use_lockfile), not a DynamoDB table.
  backend "s3" {
    key          = "envs/prod/terraform.tfstate"
    region       = "ap-southeast-1"
    encrypt      = true
    use_lockfile = true
  }
}
