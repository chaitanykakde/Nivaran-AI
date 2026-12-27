variable "project" {
  description = "Name prefix for tagged resources."
  type        = string
}

variable "environment" {
  description = "Environment name."
  type        = string
}

variable "db_name" {
  description = "Initial database name."
  type        = string
  default     = "nivaran"
}

variable "db_username" {
  description = "Master username for RDS."
  type        = string
  default     = "nivaran"
}

variable "db_instance_class" {
  description = "Lowest-cost Postgres instance class for this account/region."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_engine_version" {
  description = "PostgreSQL engine version."
  type        = string
  default     = "16.11"
}

variable "allocated_storage" {
  description = "Allocated storage in GiB."
  type        = number
  default     = 20
}

variable "allowed_cidr" {
  description = "CIDR allowed to reach Postgres. Scope this to the current dev/runner IP."
  type        = string
}

variable "publicly_accessible" {
  description = "Dev-only public endpoint so a laptop can seed RDS without a NAT Gateway or bastion."
  type        = bool
  default     = true
}
