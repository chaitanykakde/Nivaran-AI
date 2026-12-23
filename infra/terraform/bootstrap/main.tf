# Low-credit Part 1 bootstrap: media bucket + SQS/DLQ only.
# No NAT Gateway, RDS, ECS, or EC2.

resource "random_id" "suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "media" {
  bucket        = "${var.project_name}-${var.env}-media-${random_id.suffix.hex}"
  force_destroy = var.env == "dev"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "media" {
  bucket = aws_s3_bucket.media.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = false
  }
}

resource "aws_s3_bucket_public_access_block" "media" {
  bucket = aws_s3_bucket.media.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "media" {
  bucket = aws_s3_bucket.media.id

  rule {
    id     = "expire-drafts-after-1-day"
    status = "Enabled"

    filter {
      prefix = "drafts/"
    }

    expiration {
      days = 1
    }
  }

  depends_on = [aws_s3_bucket_public_access_block.media]
}

resource "aws_s3_bucket_policy" "media_tls" {
  bucket = aws_s3_bucket.media.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource = [
          aws_s3_bucket.media.arn,
          "${aws_s3_bucket.media.arn}/*",
        ]
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      }
    ]
  })

  depends_on = [aws_s3_bucket_public_access_block.media]
}

resource "aws_sqs_queue" "grievance_dlq" {
  name                      = "grievance-dlq"
  message_retention_seconds = 1209600 # 14 days
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "grievance_submitted" {
  name                       = "grievance-submitted"
  visibility_timeout_seconds = 60
  sqs_managed_sse_enabled    = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.grievance_dlq.arn
    maxReceiveCount     = 3
  })
}
