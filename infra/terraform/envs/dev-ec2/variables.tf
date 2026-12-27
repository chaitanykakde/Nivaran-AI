# Inputs for the dev-ec2 root.

variable "aws_region" {
  description = "AWS region."
  type        = string
  default     = "ap-south-1"
}

variable "operator_cidr" {
  description = "CIDR allowed to reach SSH (22) and the app port. Scope to the operator IP, e.g. 203.0.113.4/32."
  type        = string
}

variable "public_key" {
  description = "SSH public key material (contents of your .pub file) for the instance key pair."
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type (x86_64)."
  type        = string
  default     = "t3.micro"
}
