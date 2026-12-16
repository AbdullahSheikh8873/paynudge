# How GitHub Actions gets into AWS without a stored key (spec Phase 3 task 1, SEC-05, ADR 0020):
# a workflow asks GitHub for a signed token, AWS checks it against the provider below, and the role
# gives back credentials that expire after an hour.
#
# It lives in the bootstrap, not in envs/prod, so it survives a destroy of the environment.

locals {
  # The "sub" claim of this repository's tokens. GitHub adds the owner ID and the repository ID
  # (after each "@") for repositories created since 2026-07-15, so a deleted and re-created
  # repository with the same name is not trusted. Exactly as GitHub reports it (read-only):
  #   gh api repos/AbdullahSheikh8873/paynudge/actions/oidc/customization/sub
  # The IDs are public; they are not secrets.
  github_subject_prefix = "repo:AbdullahSheikh8873@201005967/paynudge@1481386357"

  # The repositories themselves are created in envs/prod/ecr.tf. An IAM policy may name an ARN
  # that does not exist yet, so the bootstrap can be applied first.
  ecr_repository_arns = [
    for name in ["api", "web", "worker"] :
    "arn:aws:ecr:ap-southeast-1:${data.aws_caller_identity.current.account_id}:repository/paynudge/${name}"
  ]
}

# No thumbprint: AWS validates this provider's certificate with its own list of trusted CAs.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# Only a workflow running on this repository's main branch. Both values are compared exactly (no
# wildcard), so a pull request, another branch, a tag or a fork cannot assume the role. Phase 5 adds
# the subject of the `prod` environment together with the deploy job.
data "aws_iam_policy_document" "github_actions_trust" {
  statement {
    sid     = "GitHubActionsOnMain"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_subject_prefix}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "github_actions" {
  name                 = "paynudge-github-actions"
  description          = "GitHub Actions on the main branch of the paynudge repository: push images to ECR"
  assume_role_policy   = data.aws_iam_policy_document.github_actions_trust.json
  max_session_duration = 3600
}

# Push to the three PayNudge repositories, and nothing else. Phase 5 adds ssm:SendCommand on the
# app instance when the deploy job exists; until then the role cannot touch the server.
data "aws_iam_policy_document" "github_actions" {
  # The registry login. AWS does not support limiting this action to a resource.
  statement {
    sid       = "LogInToEcr"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  # The last two actions are reads: push-image.sh fetches the pushed manifest and image
  # configuration back and compares them with the scanned image (ADR 0016).
  statement {
    sid    = "PushPaynudgeImages"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:InitiateLayerUpload",
      "ecr:UploadLayerPart",
      "ecr:CompleteLayerUpload",
      "ecr:PutImage",
      "ecr:BatchGetImage",
      "ecr:GetDownloadUrlForLayer",
    ]
    resources = local.ecr_repository_arns
  }
}

resource "aws_iam_role_policy" "github_actions" {
  name   = "paynudge-github-actions"
  role   = aws_iam_role.github_actions.id
  policy = data.aws_iam_policy_document.github_actions.json
}
