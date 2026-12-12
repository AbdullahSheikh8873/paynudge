# Credentials come from the environment only (AWS_PROFILE after `aws login`, later the GitHub
# OIDC role), never from a file in this repository. No access keys, no profile name here.
provider "aws" {
  # The only region the project uses (docs/versions.md, ADR 0018).
  region = "ap-southeast-1"

  default_tags {
    tags = local.common_tags
  }
}

locals {
  # The mandatory tag set decided in Phase 0, keys exactly as recorded in docs/versions.md. Also
  # set explicitly on the instance's root volume (compute.tf), which default_tags does not reach
  # in every provider version.
  common_tags = {
    project      = "paynudge"
    env          = "prod"
    owner        = "abdullah-sheikh"
    "managed-by" = "terraform"
  }
}
