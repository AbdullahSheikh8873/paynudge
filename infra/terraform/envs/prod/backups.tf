# The database backup bucket (spec Phase 3 task 2): nightly pg_dump files are uploaded here by
# backup.sh from Phase 4. Versioned, encrypted, private, TLS only, and every object expires after
# 30 days. The name ends with the account ID, read at plan time (never written in the repo).
#
# force_destroy = true, unlike the state bucket: `terraform destroy` must remove the whole
# environment (P3-AC-02) even when the bucket holds dumps. The trade-off, approved for PR 2 and
# recorded in ADR 0019: destroying the environment deletes every backup with it. Copy any dump you
# want to keep before running a destroy (runbook).
#
# Server access logging is not enabled, as for the state bucket (ADR 0018): it would need a second
# bucket; Trivy reports it as AWS-0089 (LOW).
resource "aws_s3_bucket" "backups" {
  bucket        = "paynudge-backups-${local.account_id}"
  force_destroy = true

  tags = {
    Name = "paynudge-backups"
  }
}

resource "aws_s3_bucket_versioning" "backups" {
  bucket = aws_s3_bucket.backups.id

  versioning_configuration {
    status = "Enabled"
  }
}

# SSE-S3 (AES-256) instead of a customer managed KMS key, for the same reason as the state bucket
# (ADR 0018): a KMS key costs 1 USD a month, 5% of the budget. The dumps hold application data, so
# access is limited by IAM (the instance can only upload), Block Public Access, the TLS-only
# policy and BucketOwnerEnforced. Trivy check AWS-0132 (HIGH, "no customer managed key") is
# ignored for this resource only (ADR 0019).
#trivy:ignore:AWS-0132
resource "aws_s3_bucket_server_side_encryption_configuration" "backups" {
  bucket = aws_s3_bucket.backups.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "backups" {
  bucket = aws_s3_bucket.backups.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ACLs off: the bucket owner owns every object, and access is decided by IAM and the policy only.
resource "aws_s3_bucket_ownership_controls" "backups" {
  bucket = aws_s3_bucket.backups.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# Every dump expires 30 days after upload (spec). Versioning keeps a dump that was overwritten or
# deleted by mistake for 7 more days, so nothing stays longer than about 37 days. Unfinished
# multipart uploads are cleaned up after one day, and delete markers with no version behind them
# are removed.
resource "aws_s3_bucket_lifecycle_configuration" "backups" {
  bucket = aws_s3_bucket.backups.id

  rule {
    id     = "expire-dumps-after-30-days"
    status = "Enabled"

    filter {}

    expiration {
      days = 30
    }

    noncurrent_version_expiration {
      noncurrent_days = 7
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }

  rule {
    id     = "remove-expired-delete-markers"
    status = "Enabled"

    filter {}

    expiration {
      expired_object_delete_marker = true
    }
  }

  # Lifecycle rules on a versioned bucket need versioning to be configured first.
  depends_on = [aws_s3_bucket_versioning.backups]
}

# Deny every request that does not use TLS, for the bucket and every object in it.
data "aws_iam_policy_document" "backups_tls_only" {
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    resources = [
      aws_s3_bucket.backups.arn,
      "${aws_s3_bucket.backups.arn}/*",
    ]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "backups" {
  bucket = aws_s3_bucket.backups.id
  policy = data.aws_iam_policy_document.backups_tls_only.json

  # Block Public Access first, so the bucket is never briefly without it.
  depends_on = [aws_s3_bucket_public_access_block.backups]
}
