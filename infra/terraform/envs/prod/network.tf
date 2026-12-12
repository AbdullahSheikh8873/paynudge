# One VPC, one public subnet, an internet gateway and one route table. There is deliberately no
# NAT Gateway and no private subnet: the one instance sits in the public subnet behind its
# security group (spec Phase 3 task 2, CLAUDE.md rule 11, ADR 0019).

data "aws_availability_zones" "available" {
  state = "available"
}

# VPC flow logs are off on purpose: they would add CloudWatch Logs (or a second bucket) cost for a
# one-instance project, and the security group is the access control. Trivy check AWS-0178
# (MEDIUM, "VPC flow logs not enabled") is ignored for this resource only (ADR 0019).
#trivy:ignore:AWS-0178
resource "aws_vpc" "main" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name = local.name
  }
}

# The VPC's default security group is emptied (no rules), so nothing attached to it by mistake
# can send or receive traffic.
resource "aws_default_security_group" "default" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "${local.name}-default-unused"
  }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = local.name
  }
}

# No public IP is assigned at launch: the instance gets its address from the Elastic IP only.
resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.1.0/24"
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = false

  tags = {
    Name = "${local.name}-public"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "${local.name}-public"
  }
}

resource "aws_route" "internet" {
  route_table_id         = aws_route_table.public.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.main.id
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}
