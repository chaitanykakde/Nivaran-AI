# Static SPA hosting: private S3 origin + CloudFront (CDN) with Origin Access
# Control. The bucket is never public; only CloudFront can read it. SPA routing
# sends 403/404 back to /index.html so client-side routes (e.g. /grievances) work.

locals {
  name = "${var.project}-${var.environment}-${var.site_name}"
}

# ---------------------------------------------------------------------------
# Private origin bucket (no public access; CloudFront reads via OAC).
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "site" {
  bucket        = "${local.name}-${var.bucket_suffix}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "site" {
  bucket                  = aws_s3_bucket.site.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "site" {
  bucket = aws_s3_bucket.site.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Any transient deploy/build artifact staged under deploy/ auto-expires in 1 day,
# so archives never accumulate in the bucket. Normal site assets are untouched.
resource "aws_s3_bucket_lifecycle_configuration" "site" {
  bucket = aws_s3_bucket.site.id
  rule {
    id     = "expire-deploy-artifacts"
    status = "Enabled"
    filter {
      prefix = "deploy/"
    }
    expiration {
      days = 1
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# ---------------------------------------------------------------------------
# CloudFront Origin Access Control (SigV4) — the modern replacement for OAI.
# ---------------------------------------------------------------------------
resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "${local.name}-oac"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# AWS-managed cache policy "CachingOptimized".
data "aws_cloudfront_cache_policy" "optimized" {
  name = "Managed-CachingOptimized"
}

# For the /api/* passthrough: no caching + forward everything to the backend.
data "aws_cloudfront_cache_policy" "disabled" {
  name = "Managed-CachingDisabled"
}

data "aws_cloudfront_origin_request_policy" "all_viewer" {
  name = "Managed-AllViewerExceptHostHeader"
}

locals {
  has_api     = var.api_origin_domain != null
  has_webhook = var.webhook_origin_domain != null
}

# SPA routing at the edge: rewrite extensionless frontend paths to the app's
# index.html, while passing /api and /webhook straight through (so their real
# HTTP status + JSON body reach the client, not the intake HTML page).
resource "aws_cloudfront_function" "spa_router" {
  name    = "${local.name}-spa-router"
  runtime = "cloudfront-js-2.0"
  publish = true
  code    = <<-JS
    function handler(event) {
      var request = event.request;
      var uri = request.uri;
      if (uri.indexOf('/api') === 0 || uri.indexOf('/webhook') === 0) { return request; }
      if (uri === '/citizen-app' || uri.indexOf('/citizen-app/') === 0) {
        return {
          statusCode: 404,
          statusDescription: 'Not Found',
          headers: { 'content-type': { value: 'text/plain; charset=utf-8' } },
          body: 'Not Found'
        };
      }
      if (uri === '/officer-app' || uri.indexOf('/officer-app/') === 0) {
        return {
          statusCode: 410,
          statusDescription: 'Gone',
          headers: { 'content-type': { value: 'text/plain; charset=utf-8' } },
          body: 'The Flutter officer portal has been retired.'
        };
      }
      if ('${var.site_name}' === 'admin' && (uri === '/public/telemetry' || uri.indexOf('/public/telemetry/') === 0)) {
        request.uri = '/evaluator-telemetry.html';
        return request;
      }
      var lastSeg = uri.substring(uri.lastIndexOf('/') + 1);
      if (lastSeg.indexOf('.') !== -1) { return request; }
      request.uri = '/index.html';
      return request;
    }
  JS
}

resource "aws_cloudfront_distribution" "site" {
  enabled             = true
  default_root_object = "index.html"
  comment             = local.name
  price_class         = var.price_class
  # Serve custom domains when provided; otherwise only the *.cloudfront.net domain.
  aliases             = var.aliases

  origin {
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_id                = "s3-${aws_s3_bucket.site.id}"
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  # Optional backend API origin so the HTTPS site can call /api/* same-origin
  # (CloudFront -> EC2 over HTTP), avoiding mixed-content blocks in the browser.
  dynamic "origin" {
    for_each = local.has_api ? [1] : []
    content {
      domain_name = var.api_origin_domain
      origin_id   = "api"
      custom_origin_config {
        http_port              = var.api_origin_port
        https_port             = 443
        origin_protocol_policy = "http-only"
        origin_ssl_protocols   = ["TLSv1.2"]
        origin_read_timeout    = 60
        origin_keepalive_timeout = 60
      }
    }
  }

  dynamic "ordered_cache_behavior" {
    for_each = local.has_api ? [1] : []
    content {
      path_pattern             = "/api/*"
      target_origin_id         = "api"
      viewer_protocol_policy    = "redirect-to-https"
      allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
      cached_methods           = ["GET", "HEAD"]
      cache_policy_id          = data.aws_cloudfront_cache_policy.disabled.id
      origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_viewer.id
      compress                 = true
    }
  }

  # Optional WhatsApp bot origin: route /webhook* to the bot over HTTP, so Meta's
  # required HTTPS callback terminates at CloudFront.
  dynamic "origin" {
    for_each = local.has_webhook ? [1] : []
    content {
      domain_name = var.webhook_origin_domain
      origin_id   = "webhook"
      custom_origin_config {
        http_port              = var.webhook_origin_port
        https_port             = 443
        origin_protocol_policy = "http-only"
        origin_ssl_protocols   = ["TLSv1.2"]
      }
    }
  }

  dynamic "ordered_cache_behavior" {
    for_each = local.has_webhook ? [1] : []
    content {
      path_pattern             = "/webhook*"
      target_origin_id         = "webhook"
      viewer_protocol_policy   = "redirect-to-https"
      allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
      cached_methods           = ["GET", "HEAD"]
      cache_policy_id          = data.aws_cloudfront_cache_policy.disabled.id
      origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_viewer.id
      compress                 = true
    }
  }

  default_cache_behavior {
    target_origin_id       = "s3-${aws_s3_bucket.site.id}"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = data.aws_cloudfront_cache_policy.optimized.id
    compress               = true

    # SPA client-side routing via a viewer-request function that rewrites
    # extensionless frontend paths to the right index.html. Crucially it leaves
    # /api and /webhook alone, so API errors (401/403/404) return as JSON instead
    # of being rewritten to the intake HTML (the old custom_error_response bug).
    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.spa_router.arn
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    # Default CloudFront cert unless an ACM cert (us-east-1) is supplied for a custom domain.
    cloudfront_default_certificate = var.acm_certificate_arn == null
    acm_certificate_arn            = var.acm_certificate_arn
    ssl_support_method             = var.acm_certificate_arn == null ? null : "sni-only"
    minimum_protocol_version       = var.acm_certificate_arn == null ? "TLSv1" : "TLSv1.2_2021"
  }
}

# ---------------------------------------------------------------------------
# Bucket policy: allow ONLY this CloudFront distribution to read objects.
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "site" {
  statement {
    sid       = "AllowCloudFrontOAC"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.site.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.site.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "site" {
  bucket = aws_s3_bucket.site.id
  policy = data.aws_iam_policy_document.site.json
}
