# Part 1 dev stack — module wiring lands in a later pass.
# Keep this environment low-credit: no NAT Gateway.

terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# module "part1_core" {
#   source = "../../modules/part1_core"
# }
#
# module "compute_ec2" {
#   source = "../../modules/compute_ec2"
#   count  = var.enable_compute_ec2 ? 1 : 0
# }
