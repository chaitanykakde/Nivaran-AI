variable "aws_region" {
  type        = string
  default     = "ap-south-1"
  description = "AWS region for the S3 buckets (CloudFront is global)."
}

variable "project" {
  type        = string
  default     = "nivaran-ai"
  description = "Project slug."
}

variable "environment" {
  type        = string
  default     = "dev"
  description = "Environment name."
}

variable "price_class" {
  type        = string
  default     = "PriceClass_100"
  description = "CloudFront price class (PriceClass_100 is cheapest)."
}

variable "api_origin_domain" {
  type        = string
  default     = "ec2-13-201-215-140.ap-south-1.compute.amazonaws.com"
  description = "Backend API origin DNS name (EC2 public DNS) for the web app's /api/* passthrough. Update if the EC2 IP changes."
}

variable "api_origin_port" {
  type        = number
  default     = 8000
  description = "HTTP port the backend API listens on."
}
