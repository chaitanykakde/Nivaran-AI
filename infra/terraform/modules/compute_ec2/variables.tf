# Inputs for the low-cost single EC2 Docker host.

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

variable "vpc_id" {
  description = "VPC the instance and its security group live in."
  type        = string
}

variable "operator_cidr" {
  description = "CIDR allowed to reach SSH (22) and the app port. Scope this to the operator's IP, e.g. 203.0.113.4/32."
  type        = string
}

variable "public_key" {
  description = "SSH public key material (e.g. contents of id_ed25519.pub) for the instance key pair."
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type. Keep it small; AMI below is x86_64 so use an x86_64 type."
  type        = string
  default     = "t3.micro"
}

variable "rds_security_group_id" {
  description = "Security group id of the (externally managed) RDS instance. An ingress rule for 5432 from this EC2 SG is added to it."
  type        = string
}

variable "s3_bucket_arn" {
  description = "ARN of the media S3 bucket the instance may read/write (object-level access is granted on arn + \"/*\")."
  type        = string
}

variable "sqs_arns" {
  description = "ARNs of the SQS queues the instance may send/receive/delete on (e.g. grievance-submitted and grievance-dlq)."
  type        = list(string)
}

variable "rds_secret_arn" {
  description = "ARN of the Secrets Manager secret holding RDS connection JSON; GetSecretValue is granted on it."
  type        = string
}

variable "app_port" {
  description = "TCP port the containerized API listens on and that operator_cidr is allowed to reach."
  type        = number
  default     = 8000
}
