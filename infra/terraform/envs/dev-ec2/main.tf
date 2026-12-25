# Standalone root for the dev EC2 Docker host.
#
# This root has its OWN LOCAL state (no backend block) and does NOT manage the
# VPC, RDS, S3 or SQS — those live in the collaborator's separate state and are
# referenced by hardcoded ids/ARNs via locals, or by data source. This keeps
# the two states conflict-free.

terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "nivaran-ai"
      Environment = "dev"
      ManagedBy   = "terraform"
      Component   = "compute-ec2"
    }
  }
}

# Externally managed shared infra (separate state). Referenced only.
locals {
  vpc_id                = "vpc-06cb43eec2f8ca028"           # account default VPC
  rds_security_group_id = "sg-0ad17777ff8668d9c"            # RDS SG, Postgres 5432
  s3_bucket_arn         = "arn:aws:s3:::nivaran-ai-dev-media-525f08e6"
  sqs_arns = [
    "arn:aws:sqs:ap-south-1:661753830604:grievance-submitted",
    "arn:aws:sqs:ap-south-1:661753830604:grievance-dlq",
    "arn:aws:sqs:ap-south-1:661753830604:route-ready",
    "arn:aws:sqs:ap-south-1:661753830604:route-ready-dlq",
  ]
}

# Resolve the RDS secret ARN by name (secret itself is managed elsewhere).
data "aws_secretsmanager_secret" "rds" {
  name = "nivaran-ai/dev/rds"
}

module "compute_ec2" {
  source = "../../modules/compute_ec2"

  project       = "nivaran-ai"
  environment   = "dev"
  vpc_id        = local.vpc_id
  operator_cidr = var.operator_cidr
  public_key    = var.public_key
  instance_type = var.instance_type

  rds_security_group_id = local.rds_security_group_id
  s3_bucket_arn         = local.s3_bucket_arn
  sqs_arns              = local.sqs_arns
  rds_secret_arn        = data.aws_secretsmanager_secret.rds.arn
}
