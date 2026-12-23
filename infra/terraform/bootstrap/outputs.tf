output "s3_media_bucket" {
  description = "S3 bucket for optional draft/grievance media. Raw Web/App audio is never stored."
  value       = aws_s3_bucket.media.bucket
}

output "sqs_queue_url" {
  description = "URL of the grievance-submitted queue."
  value       = aws_sqs_queue.grievance_submitted.url
}

output "sqs_dlq_url" {
  description = "URL of the grievance-dlq dead-letter queue."
  value       = aws_sqs_queue.grievance_dlq.url
}
