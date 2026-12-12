# Three image repositories (spec Phase 3 task 2, SEC-12): tags are immutable, so a pushed
# full-git-SHA tag can never point at another image; every push is scanned (basic scanning, free);
# a lifecycle policy keeps the last 20 images per repository.
#
# Encryption is AES-256 with keys managed by ECR, not a customer managed KMS key (1 USD a month);
# Trivy reports this as AWS-0033 (LOW).
#
# force_delete = true: `terraform destroy` removes a repository even when it holds images, so the
# whole environment can be destroyed (P3-AC-02). The trade-off, approved for PR 2 and recorded in
# ADR 0019: a destroy deletes the images too. They can be rebuilt from any commit, because every
# tag is a git SHA.
locals {
  ecr_repositories = toset(["api", "web", "worker"])
}

resource "aws_ecr_repository" "app" {
  for_each = local.ecr_repositories

  name                 = "paynudge/${each.key}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  for_each = aws_ecr_repository.app

  repository = each.value.name
  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep the last 20 images, tagged or not"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 20
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}
