# Credentials come from the environment only (AWS_PROFILE after `aws login`, later the GitHub
# OIDC role), never from a file in this repository. No access keys, no profile name here.
provider "aws" {
  # The only region the project uses (docs/versions.md, ADR 0018).
  region = "ap-southeast-1"

  # The mandatory tag set decided in Phase 0, keys exactly as recorded in docs/versions.md.
  default_tags {
    tags = {
      project      = "paynudge"
      env          = "prod"
      owner        = "abdullah-sheikh"
      "managed-by" = "terraform"
    }
  }
}
