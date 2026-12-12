# Values that belong to the owner, not to the code. They have no default and are set in
# terraform.tfvars, which Git ignores (*.tfvars); terraform.tfvars.example shows the format with
# CHANGE_ME placeholders. None of them is a secret, but none is committed either.

variable "ssh_allowed_cidr" {
  description = "The owner's public IPv4 address as a /32: the only source allowed on port 22 (P3-AC-05)."
  type        = string

  validation {
    condition = (
      can(regex("^([0-9]{1,3}\\.){3}[0-9]{1,3}/32$", var.ssh_allowed_cidr))
      && can(cidrhost(var.ssh_allowed_cidr, 0))
      && var.ssh_allowed_cidr != "0.0.0.0/32"
    )
    error_message = "Use one IPv4 address with /32, for example 203.0.113.7/32 (runbook: terraform-prod-environment.md)."
  }
}

variable "ssh_public_key" {
  description = "The owner's SSH public key (the one line of ~/.ssh/<name>.pub, type ed25519). Never the private key."
  type        = string

  validation {
    condition     = can(regex("^ssh-ed25519 [A-Za-z0-9+/]+={0,2}( .*)?$", trimspace(var.ssh_public_key)))
    error_message = "Paste the single line of an ed25519 public key (it starts with \"ssh-ed25519 \"); never the private key."
  }
}

variable "ses_email_identities" {
  description = "Email addresses to verify in SES: the sender and the owner's own test recipients (SES sandbox)."
  type        = set(string)

  validation {
    condition     = length(var.ses_email_identities) > 0 && alltrue([for e in var.ses_email_identities : can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", e))])
    error_message = "Give at least one email address, each of the form name@example.com."
  }
}
