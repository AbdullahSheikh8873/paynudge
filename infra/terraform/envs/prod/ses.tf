# Amazon SES email identities (spec Phase 3 task 2): the sender address and the owner's own test
# recipients. The account stays in the SES sandbox, where both the sender and every recipient
# must be verified; that is enough for this project (spec Section 5). Creating an identity makes
# SES send a verification email; the owner clicks the link in each one (runbook). The addresses
# come from terraform.tfvars, never from a committed file.
#
# The SMTP credentials for the worker (SES_SMTP_USER, SES_SMTP_PASSWORD) are not created here:
# the owner puts them into SSM Parameter Store with the CLI (spec Phase 3 task 3).
resource "aws_sesv2_email_identity" "owner" {
  for_each = var.ses_email_identities

  email_identity = each.value
}
