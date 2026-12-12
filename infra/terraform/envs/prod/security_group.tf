# The one security group of the instance (spec Phase 3 task 2, SEC-08): HTTP and HTTPS from
# anywhere, SSH from the owner's IP only, all outbound. No database, Redis or metrics port is
# opened; inside the instance only Caddy publishes a host port (Phase 4). Each rule is its own
# resource, so every rule has a description and can be changed without touching the others.
resource "aws_security_group" "app" {
  name        = "${local.name}-app"
  description = "PayNudge app server: 80 and 443 from anywhere, 22 from the owner only"
  vpc_id      = aws_vpc.main.id

  tags = {
    Name = "${local.name}-app"
  }
}

# Ports 80 and 443 must be open to the internet: it is a public website, and Let's Encrypt
# validates the certificate over port 80 (Caddy then redirects HTTP to HTTPS). No Trivy ignore is
# needed: Trivy 0.77's AWS-0107 flags only SSH and RDP open to the world, and it does fail if the
# SSH rule below is opened to 0.0.0.0/0 (tested, ADR 0019).
resource "aws_vpc_security_group_ingress_rule" "web" {
  for_each = {
    http  = 80
    https = 443
  }

  security_group_id = aws_security_group.app.id
  description       = "${upper(each.key)} from anywhere (public website)"
  ip_protocol       = "tcp"
  from_port         = each.value
  to_port           = each.value
  cidr_ipv4         = "0.0.0.0/0"

  tags = {
    Name = "${local.name}-${each.key}"
  }
}

# SSH only from the owner's /32 (P3-AC-05). When the home IP changes, edit terraform.tfvars and
# plan/apply again; SSM Session Manager works without port 22 (runbook).
resource "aws_vpc_security_group_ingress_rule" "ssh" {
  security_group_id = aws_security_group.app.id
  description       = "SSH from the owner's IP only"
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
  cidr_ipv4         = var.ssh_allowed_cidr

  tags = {
    Name = "${local.name}-ssh"
  }
}

# All outbound traffic, as the spec asks: the instance pulls images from ECR, packages from the
# Amazon Linux and Docker repositories, certificates from Let's Encrypt, and talks to SSM, S3 and
# SES over their public endpoints (there are no VPC endpoints, which cost money). Restricting
# egress to a list of AWS and third-party IP ranges would break with every range change. Trivy
# check AWS-0104 (CRITICAL, "unrestricted egress") is ignored for this rule only (ADR 0019).
#trivy:ignore:AWS-0104
resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.app.id
  description       = "All outbound traffic (ECR, SSM, S3, SES, package and certificate downloads)"
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"

  tags = {
    Name = "${local.name}-egress"
  }
}
