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
