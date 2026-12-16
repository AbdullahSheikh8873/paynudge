# The one application server (spec Phase 3 task 2): EC2 t3.small running Amazon Linux 2023, with
# an encrypted 30 GB gp3 root volume, IMDSv2 required, and an Elastic IP. Docker, the stack and
# the hardening are installed by Ansible in Phase 4, so there is no user data here.

locals {
  # Pinned Amazon Linux 2023 release (docs/versions.md): release 2023.12.20261204, kernel 6.18,
  # x86_64 (t3 is Intel/AMD), the standard image (not "minimal"). The wildcard covers only the
  # build number that AWS appends (".0", ".1"). Change the pin deliberately, in a pull request.
  ami_name_pattern = "al2023-ami-2023.12.20261204.*-kernel-6.18-x86_64"

  # Not a variable on purpose: a larger type changes the bill (CLAUDE.md rule 11, ADR 0019).
  instance_type = "t3.small"
}

data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = [local.ami_name_pattern]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# The owner's SSH public key (ed25519). The private key stays in ~/.ssh in WSL and never comes
# near this repository (runbook).
resource "aws_key_pair" "owner" {
  key_name   = "${local.name}-owner"
  public_key = var.ssh_public_key
}

resource "aws_instance" "app" {
  ami                    = data.aws_ami.al2023.id
  instance_type          = local.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.app.id]
  iam_instance_profile   = aws_iam_instance_profile.instance.name
  key_name               = aws_key_pair.owner.key_name

  # No automatic public IP: the subnet has map_public_ip_on_launch = false, so the only public
  # address is the Elastic IP below. associate_public_ip_address is left out on purpose: AWS reports
  # it as true once the Elastic IP is associated, and "false" here would force a replacement.

  # Basic (5-minute) CloudWatch metrics are free; detailed monitoring is not.
  monitoring = false

  # "standard" credit mode: when the CPU credits run out the instance is throttled to its
  # baseline instead of being billed for surplus credits ("unlimited", the T3 default).
  credit_specification {
    cpu_credits = "standard"
  }

  # IMDSv2 only (SEC-10). Hop limit 2, not 1: a container on a Docker bridge network is one hop
  # further away than the host, and the api and worker containers get their SES credentials from
  # the instance role (ADR 0008). With 1 they could not send any email. The cost is that any
  # container that can leave its Docker network can use the role; deploy/prod (Phase 4) therefore
  # keeps PostgreSQL and Redis on an internal network (ADR 0020).
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
    instance_metadata_tags      = "disabled"
  }

  # Encrypted with the AWS managed key aws/ebs (free). PostgreSQL's data lives on this volume
  # (spec 4.2), so it is deleted with the instance: backups go to the backup bucket.
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    encrypted             = true
    delete_on_termination = true

    tags = merge(local.common_tags, {
      Name = "${local.name}-root"
    })
  }

  tags = {
    Name = "${local.name}-app"
  }

  lifecycle {
    # A newer build of the pinned AMI must not replace the instance on its own: a replacement
    # deletes the root volume and the database on it. To move to a new AMI, change the pin and
    # replace the instance deliberately (`terraform apply -replace=aws_instance.app`, after a
    # backup), as the runbook says.
    ignore_changes = [ami]
  }
}

# The Elastic IP keeps the same address across stop and start, which the Phase 4 hostname
# (paynudge-<ip-with-dashes>.sslip.io) and the Ansible inventory depend on. It is billed as a
# public IPv4 address every hour, also while the instance is stopped (ADR 0019).
resource "aws_eip" "app" {
  domain = "vpc"

  tags = {
    Name = "${local.name}-app"
  }

  # An Elastic IP in a VPC needs the internet gateway to exist first.
  depends_on = [aws_internet_gateway.main]
}

resource "aws_eip_association" "app" {
  instance_id   = aws_instance.app.id
  allocation_id = aws_eip.app.id
}
