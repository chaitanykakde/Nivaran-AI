# Single low-cost EC2 Docker host for the Nivaran backend (API + worker).
#
# Low-credit posture: one small instance, public IP (no NAT Gateway/bastion),
# encrypted gp3 root, IMDSv2 enforced. RDS/VPC/S3/SQS/secret are managed
# elsewhere and only referenced here.

locals {
  name = "${var.project}-${var.environment}"
}

# ---------------------------------------------------------------------------
# AMI: Amazon Linux 2023, x86_64, latest (resolved from the public SSM param).
# ---------------------------------------------------------------------------
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

# ---------------------------------------------------------------------------
# A default public subnet of the VPC. Pick the first subnet returned for the
# VPC; in a default VPC every subnet is public (has a route to the IGW).
# ---------------------------------------------------------------------------
data "aws_subnets" "vpc" {
  filter {
    name   = "vpc-id"
    values = [var.vpc_id]
  }
}

# ---------------------------------------------------------------------------
# SSH key pair from caller-supplied public key material.
# ---------------------------------------------------------------------------
resource "aws_key_pair" "ec2" {
  key_name   = "${local.name}-ec2"
  public_key = var.public_key

  tags = {
    Name = "${local.name}-ec2"
  }
}

# ---------------------------------------------------------------------------
# Security group: SSH + app port from the operator CIDR only; egress open.
# ---------------------------------------------------------------------------
resource "aws_security_group" "ec2" {
  name        = "${local.name}-ec2"
  description = "SSH and app ingress scoped to the operator CIDR for the Nivaran Docker host"
  vpc_id      = var.vpc_id

  ingress {
    description = "SSH from operator"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.operator_cidr]
  }

  ingress {
    # Public client-facing API (web/mobile). SSH (22) above stays operator-only.
    description = "App port public"
    from_port   = var.app_port
    to_port     = var.app_port
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "All outbound"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${local.name}-ec2"
  }
}

# Allow EC2 -> RDS (5432) by adding an ingress rule to the RDS SG, sourced from
# this EC2 SG. Keeps RDS public /32 access untouched (managed by the other root).
resource "aws_security_group_rule" "ec2_to_rds" {
  description              = "Postgres from the Nivaran EC2 host"
  type                     = "ingress"
  protocol                 = "tcp"
  from_port                = 5432
  to_port                  = 5432
  security_group_id        = var.rds_security_group_id
  source_security_group_id = aws_security_group.ec2.id
}

# ---------------------------------------------------------------------------
# IAM: instance role with scoped S3 / SQS / Secrets Manager access.
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ec2" {
  name               = "${local.name}-ec2"
  assume_role_policy = data.aws_iam_policy_document.assume.json

  tags = {
    Name = "${local.name}-ec2"
  }
}

data "aws_iam_policy_document" "app" {
  # S3: object-level read/write plus list on the media bucket.
  statement {
    sid    = "S3Objects"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
    ]
    resources = ["${var.s3_bucket_arn}/*"]
  }

  statement {
    sid    = "S3List"
    effect = "Allow"
    actions = [
      "s3:ListBucket",
    ]
    resources = [var.s3_bucket_arn]
  }

  # SQS: send/receive/delete/attributes on the grievance queues.
  statement {
    sid    = "SQS"
    effect = "Allow"
    actions = [
      "sqs:SendMessage",
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
    ]
    resources = var.sqs_arns
  }

  # Secrets Manager: read the RDS connection secret only.
  statement {
    sid    = "RdsSecret"
    effect = "Allow"
    actions = [
      "secretsmanager:GetSecretValue",
    ]
    resources = [var.rds_secret_arn]
  }
}

resource "aws_iam_role_policy" "app" {
  name   = "${local.name}-ec2-app"
  role   = aws_iam_role.ec2.id
  policy = data.aws_iam_policy_document.app.json
}

resource "aws_iam_instance_profile" "ec2" {
  name = "${local.name}-ec2"
  role = aws_iam_role.ec2.name
}

# ---------------------------------------------------------------------------
# User data: install Docker + compose plugin + rsync, prep /opt/nivaran.
# ---------------------------------------------------------------------------
locals {
  user_data = <<-EOF
    #!/bin/bash
    set -euxo pipefail
    dnf update -y
    dnf install -y docker rsync
    systemctl enable --now docker
    usermod -aG docker ec2-user
    # Docker Compose v2 plugin (dnf package name on AL2023).
    dnf install -y docker-compose-plugin || true
    # Fallback: install the compose plugin binary if the package was unavailable.
    if ! docker compose version >/dev/null 2>&1; then
      mkdir -p /usr/libexec/docker/cli-plugins
      curl -fsSL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64" \
        -o /usr/libexec/docker/cli-plugins/docker-compose
      chmod +x /usr/libexec/docker/cli-plugins/docker-compose
    fi
    # Buildx plugin (required by `docker compose build`).
    dnf install -y docker-buildx-plugin || true
    if ! docker buildx version >/dev/null 2>&1; then
      mkdir -p /usr/libexec/docker/cli-plugins
      curl -fsSL "https://github.com/docker/buildx/releases/download/v0.17.1/buildx-v0.17.1.linux-amd64" \
        -o /usr/libexec/docker/cli-plugins/docker-buildx
      chmod +x /usr/libexec/docker/cli-plugins/docker-buildx
    fi
    mkdir -p /opt/nivaran
    chown ec2-user:ec2-user /opt/nivaran
  EOF
}

# ---------------------------------------------------------------------------
# The instance.
# ---------------------------------------------------------------------------
resource "aws_instance" "ec2" {
  ami                         = data.aws_ssm_parameter.al2023.value
  instance_type               = var.instance_type
  key_name                    = aws_key_pair.ec2.key_name
  subnet_id                   = data.aws_subnets.vpc.ids[0]
  vpc_security_group_ids      = [aws_security_group.ec2.id]
  iam_instance_profile        = aws_iam_instance_profile.ec2.name
  associate_public_ip_address = true
  user_data                   = local.user_data

  root_block_device {
    volume_type = "gp3"
    volume_size = 20
    encrypted   = true
  }

  metadata_options {
    http_tokens   = "required" # IMDSv2 only
    http_endpoint = "enabled"
  }

  tags = {
    Name = "${local.name}-ec2"
  }
}
