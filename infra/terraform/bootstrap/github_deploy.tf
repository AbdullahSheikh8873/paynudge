# How GitHub Actions deploys without SSH and without a stored key (spec Phase 5 task 1, ADR 0026):
# the deploy job takes the role below through OIDC and asks Systems Manager to run one document on
# the app server. The document can only run deploy.sh.
#
# A role of its own, not more rights on paynudge-github-actions: the jobs that build and push images
# never need to reach the server, and the deploy job never needs to push an image.
#
# It lives in the bootstrap, so it survives a destroy of envs/prod, like the ECR push role.

locals {
  # The Name tag of the app instance (envs/prod/compute.tf). A tag instead of an instance ID: the
  # bootstrap is applied before the instance exists, and the tag stays when it is replaced.
  app_instance_name = "paynudge-prod-app"
}

# The only thing the deploy role can run. AWS-RunShellScript would accept any command as root.
# deploy.sh itself is installed by Ansible (ADR 0023) and checks its argument again.
resource "aws_ssm_document" "deploy" {
  name            = "paynudge-deploy"
  document_type   = "Command"
  document_format = "JSON"
  target_type     = "/AWS::EC2::Instance"

  content = jsonencode({
    schemaVersion = "2.2"
    description   = "Deploy one PayNudge release on the app server, or go back to the previous one"

    parameters = {
      Release = {
        type        = "String"
        description = "Full 40-character git SHA of a release in ECR, or the word: previous"
        # Checked before the value is put into the command below, so nothing else can reach the shell.
        allowedPattern = "^([0-9a-f]{40}|previous)$"
      }
    }

    mainSteps = [
      {
        name         = "deploy"
        action       = "aws:runShellScript"
        precondition = { StringEquals = ["platformType", "Linux"] }
        inputs = {
          # deploy.sh waits at most 5 minutes for the stack and about 5 for /healthz, after the pull.
          timeoutSeconds = "900"
          runCommand     = ["/opt/paynudge/deploy.sh '{{ Release }}'"]
        }
      }
    ]
  })
}

# Only a job in the `prod` environment, started from main. A job with an environment has the subject
# "...:environment:prod", which does not name the branch, so the branch is checked as well: a workflow
# on another branch could otherwise name the same environment. Every value is compared exactly.
data "aws_iam_policy_document" "github_deploy_trust" {
  statement {
    sid     = "GitHubDeployJobOnMain"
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
      values   = ["${local.github_subject_prefix}:environment:prod"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:ref"
      values   = ["refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  name                 = "paynudge-github-deploy"
  description          = "GitHub Actions deploy job (environment prod, branch main): run paynudge-deploy on the app server"
  assume_role_policy   = data.aws_iam_policy_document.github_deploy_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "github_deploy" {
  # SendCommand is checked against the document and against every target instance; both must be
  # allowed. Two statements, because the tag condition is only about the instance.
  statement {
    sid       = "UseTheDeployDocumentOnly"
    effect    = "Allow"
    actions   = ["ssm:SendCommand"]
    resources = ["arn:aws:ssm:ap-southeast-1:${data.aws_caller_identity.current.account_id}:document/${aws_ssm_document.deploy.name}"]
  }

  statement {
    sid       = "OnTheAppServerOnly"
    effect    = "Allow"
    actions   = ["ssm:SendCommand"]
    resources = ["arn:aws:ec2:ap-southeast-1:${data.aws_caller_identity.current.account_id}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "ssm:resourceTag/Name"
      values   = [local.app_instance_name]
    }
  }

  # Read the status and output of a command. AWS does not support limiting these to a resource.
  statement {
    sid    = "ReadTheResult"
    effect = "Allow"
    actions = [
      "ssm:GetCommandInvocation",
      "ssm:ListCommandInvocations",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "github_deploy" {
  name   = "paynudge-github-deploy"
  role   = aws_iam_role.github_deploy.id
  policy = data.aws_iam_policy_document.github_deploy.json
}
