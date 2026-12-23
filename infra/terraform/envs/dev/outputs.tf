output "aws_region" {
  description = "Region used by this environment."
  value       = var.aws_region
}

output "environment" {
  description = "Environment name."
  value       = var.environment
}

# Later: KMS key id, S3 bucket, SQS/DLQ URLs, RDS endpoint.
# Never output raw tokens or secrets.
