variable "aws_region" {
  description = "AWS region for the bootstrap stack."
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Name prefix for bootstrap resources."
  type        = string
  default     = "nivaran-ai"
}

variable "env" {
  description = "Environment name. The media bucket allows force_destroy only when env is dev."
  type        = string
  default     = "dev"
}
