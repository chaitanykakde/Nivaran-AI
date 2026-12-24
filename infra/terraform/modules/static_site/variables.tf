variable "project" {
  type        = string
  description = "Project slug, e.g. nivaran-ai."
}

variable "environment" {
  type        = string
  description = "Environment, e.g. dev."
}

variable "site_name" {
  type        = string
  description = "Short site identifier, e.g. web or admin."
}

variable "bucket_suffix" {
  type        = string
  description = "Random-ish suffix to keep the S3 bucket name globally unique."
}

variable "price_class" {
  type        = string
  default     = "PriceClass_100" # cheapest: NA + EU edges only.
  description = "CloudFront price class."
}

variable "aliases" {
  type        = list(string)
  default     = []
  description = "Optional custom domains (CNAMEs) for the distribution."
}

variable "acm_certificate_arn" {
  type        = string
  default     = null
  description = "Optional ACM cert ARN in us-east-1 for custom domains; null uses the default CloudFront cert."
}

variable "api_origin_domain" {
  type        = string
  default     = null
  description = "Optional backend API origin DNS name (NOT an IP) for /api/* passthrough, e.g. ec2-x-x-x-x.ap-south-1.compute.amazonaws.com. Null = static-only site."
}

variable "api_origin_port" {
  type        = number
  default     = 8000
  description = "HTTP port the API origin listens on."
}

variable "webhook_origin_domain" {
  type        = string
  default     = null
  description = "Optional WhatsApp bot origin DNS name for /webhook* passthrough. Null = no webhook route."
}

variable "webhook_origin_port" {
  type        = number
  default     = 8001
  description = "HTTP port the WhatsApp bot listens on."
}
