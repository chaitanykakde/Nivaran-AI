output "web_bucket" {
  value       = module.web.bucket_name
  description = "Citizen web app S3 bucket."
}

output "web_url" {
  value       = "https://${module.web.cloudfront_domain}"
  description = "Citizen web app CloudFront URL."
}

output "web_distribution_id" {
  value = module.web.distribution_id
}

output "whatsapp_webhook_url" {
  value       = "https://${module.web.cloudfront_domain}/webhook"
  description = "Public HTTPS callback URL to register in Meta WhatsApp Cloud API."
}

output "admin_bucket" {
  value       = module.admin.bucket_name
  description = "Officer admin S3 bucket."
}

output "admin_url" {
  value       = "https://${module.admin.cloudfront_domain}"
  description = "Officer admin CloudFront URL."
}

output "admin_distribution_id" {
  value = module.admin.distribution_id
}
