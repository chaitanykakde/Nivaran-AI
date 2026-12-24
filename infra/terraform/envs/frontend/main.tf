# Standalone root for the Nivaran static frontends (citizen web + officer admin),
# each served from a private S3 bucket behind its own CloudFront (CDN) distribution.
# Own LOCAL state (no backend block), independent of the backend/compute roots.
#
# Deploy: `terraform apply`, then build + upload with scripts/deploy_frontend.sh.

terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "nivaran-ai"
      Environment = var.environment
      ManagedBy   = "terraform"
      Component   = "frontend"
    }
  }
}

# Short suffix keeps S3 bucket names globally unique without manual edits.
resource "random_id" "suffix" {
  byte_length = 4
}

module "web" {
  source        = "../../modules/static_site"
  project       = var.project
  environment   = var.environment
  site_name     = "web"
  bucket_suffix = random_id.suffix.hex
  price_class   = var.price_class
  # Route /api/* through this distribution to the backend EC2 so the HTTPS site
  # can reach the (HTTP) API same-origin. Build the web app with VITE_API_BASE="".
  api_origin_domain = var.api_origin_domain
  api_origin_port   = var.api_origin_port
  # /webhook* on the citizen distribution -> WhatsApp bot (port 8001) over HTTP.
  webhook_origin_domain = var.api_origin_domain
  webhook_origin_port   = 8001
}

module "admin" {
  source        = "../../modules/static_site"
  project       = var.project
  environment   = var.environment
  site_name     = "admin"
  bucket_suffix = random_id.suffix.hex
  price_class   = var.price_class
}
