# Part 1 dev stack. Low-credit: no NAT Gateway, no Multi-AZ, optional EC2 stays off.

terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
      Component   = "part1-dev"
    }
  }
}

module "part1_core" {
  source = "../../modules/part1_core"

  project             = var.project
  environment         = var.environment
  allowed_cidr        = var.allowed_cidr
  publicly_accessible = var.rds_publicly_accessible
  db_instance_class   = var.db_instance_class
  db_engine_version   = var.db_engine_version
}
