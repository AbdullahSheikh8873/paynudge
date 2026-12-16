# The instance's identity (spec Phase 3 task 2, SEC-05): an IAM role used through an instance
# profile, so the server never holds a static AWS key. It may:
#   - register with Systems Manager (Session Manager, Run Command for deploy.sh in Phase 5);
#   - pull images from ECR (read only);
#   - read the parameters under /paynudge/prod/ (the runtime secrets, created by the owner with the
#     CLI, never in Terraform: spec Phase 3 task 3);
#   - write database dumps into the backup bucket (no read, list or delete);
#   - send email through SES from the owner's verified identities (ADR 0008, ADR 0020).
# The api and worker containers use this role too, for SES only: see the hop limit in compute.tf.
# SecureString parameters use the AWS managed key aws/ssm, whose key policy already allows
# decryption through SSM for principals of this account; no kms:Decrypt statement is needed.

data "aws_iam_policy_document" "ec2_assume_role" {
  statement {
    sid     = "Ec2AssumesThisRole"
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instance" {
  name               = "${local.name}-instance"
  description        = "PayNudge prod EC2 instance: SSM, ECR pull, /paynudge/prod parameters, backup upload"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume_role.json
}

# AWS managed policies, as named in the spec.
resource "aws_iam_role_policy_attachment" "managed" {
  for_each = {
    ssm_core = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
    ecr_read = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
  }

  role       = aws_iam_role.instance.name
  policy_arn = each.value
}

data "aws_iam_policy_document" "instance" {
  # /paynudge/prod/* rather than the spec's /paynudge/*: the instance reads only the prod
  # secrets (approved for Phase 3 PR 2, ADR 0019). GetParametersByPath is checked against the
  # path itself, so the path is listed as well as its children.
  statement {
    sid    = "ReadProdParameters"
    effect = "Allow"
    actions = [
      "ssm:GetParameter",
      "ssm:GetParameters",
      "ssm:GetParametersByPath",
    ]
    resources = [
      "arn:aws:ssm:${local.region}:${local.account_id}:parameter/paynudge/prod",
      "arn:aws:ssm:${local.region}:${local.account_id}:parameter/paynudge/prod/*",
    ]
  }

  # Upload only: a compromised instance can add a dump but cannot read, list or delete the
  # existing ones. Phase 6 (restore) may add s3:GetObject when it is needed.
  statement {
    sid       = "UploadDatabaseBackups"
    effect    = "Allow"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.backups.arn}/*"]
  }

  # The SES v2 API call in apps/api/src/paynudge/mailer.py. Every verified identity is listed,
  # sender and test recipients alike, so the policy needs no separate "which one is the sender"
  # variable; all of them are the owner's own addresses.
  statement {
    sid       = "SendEmailFromVerifiedIdentities"
    effect    = "Allow"
    actions   = ["ses:SendEmail"]
    resources = [for identity in aws_sesv2_email_identity.owner : identity.arn]
  }
}

resource "aws_iam_role_policy" "instance" {
  name   = "${local.name}-instance"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.instance.json
}

resource "aws_iam_instance_profile" "instance" {
  name = "${local.name}-instance"
  role = aws_iam_role.instance.name
}
