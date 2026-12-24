output "bucket_name" {
  value       = aws_s3_bucket.site.id
  description = "S3 origin bucket to sync the built site into."
}

output "distribution_id" {
  value       = aws_cloudfront_distribution.site.id
  description = "CloudFront distribution id (for cache invalidations)."
}

output "cloudfront_domain" {
  value       = aws_cloudfront_distribution.site.domain_name
  description = "The https://<domain> the site is served from."
}
