variable "aws_region" {
  description = "AWS region for the Part 1 dev environment."
  type        = string
  default     = "ap-south-1"
}

variable "project" {
  description = "Name prefix for tagged resources."
  type        = string
  default     = "nivaran-ai"
}

variable "environment" {
  description = "Environment name."
  type        = string
  default     = "dev"
}

variable "enable_compute_ec2" {
  description = "Optional single low-cost EC2/Docker host. Off by default to protect credits."
  type        = bool
  default     = false
}

variable "allowed_cidr" {
  description = "CIDR allowed to reach RDS. Set to the current dev/runner public IP as /32."
  type        = string
}

variable "rds_publicly_accessible" {
  description = "Dev-only public RDS endpoint so seeding works without a NAT Gateway."
  type        = bool
  default     = true
}

variable "db_instance_class" {
  description = "RDS instance class."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_engine_version" {
  description = "PostgreSQL engine version."
  type        = string
  default     = "16.11"
}
