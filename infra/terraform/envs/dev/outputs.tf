output "aws_region" {
  description = "Region used by this environment."
  value       = var.aws_region
}

output "environment" {
  description = "Environment name."
  value       = var.environment
}

output "rds_endpoint" {
  description = "RDS hostname."
  value       = module.part1_core.rds_endpoint
}

output "rds_port" {
  description = "RDS port."
  value       = module.part1_core.rds_port
}

output "rds_db_name" {
  description = "Initial database name."
  value       = module.part1_core.rds_db_name
}

output "rds_secret_arn" {
  description = "Secrets Manager ARN for the RDS connection JSON."
  value       = module.part1_core.rds_secret_arn
}

output "rds_kms_key_arn" {
  description = "KMS key used by RDS and the DB secret."
  value       = module.part1_core.rds_kms_key_arn
}
