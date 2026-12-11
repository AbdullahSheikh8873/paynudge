# The account ID is read from the caller's credentials at plan time, so it is never written into
# this repository.
data "aws_caller_identity" "current" {}

locals {
  state_bucket_name = "${var.state_bucket_prefix}-${data.aws_caller_identity.current.account_id}"
}

# force_destroy stays false: Terraform refuses to delete the bucket while it still holds state
# files (every version of them). Emptying it is a deliberate manual step in the runbook.
#
# Not enabled, by choice (ADR 0018): server access logging (it needs a second bucket for one
# person's state files; CloudTrail already records who changed the bucket) and a lifecycle rule
# (state files are a few kilobytes, and old versions are the recovery path).
resource "aws_s3_bucket" "state" {
  bucket        = local.state_bucket_name
  force_destroy = false
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

# SSE-S3 (AES-256, keys managed by S3) instead of a customer managed KMS key: a KMS key costs
# 1 USD a month, which is 5% of the project budget, for state files that hold no application
# secret (secrets live in SSM Parameter Store and are never put in Terraform). Access is limited
# by IAM, the TLS-only policy below and Block Public Access. Trivy check AWS-0132 (HIGH, "no
# customer managed key") is therefore ignored for this resource only: ADR 0018, spec P3-AC-04.
#trivy:ignore:AWS-0132
resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket = aws_s3_bucket.state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ACLs off: the bucket owner owns every object, and access is decided by IAM and the policy only.
resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# Deny every request that does not use TLS, for the bucket and every object in it.
data "aws_iam_policy_document" "state_tls_only" {
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    resources = [
      aws_s3_bucket.state.arn,
      "${aws_s3_bucket.state.arn}/*",
    ]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = data.aws_iam_policy_document.state_tls_only.json

  # Block Public Access first, so the bucket is never briefly without it.
  depends_on = [aws_s3_bucket_public_access_block.state]
}
