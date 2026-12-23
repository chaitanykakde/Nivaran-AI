output "rds_endpoint" {
  description = "RDS hostname."
  value       = aws_db_instance.postgres.address
}

output "rds_port" {
  description = "RDS port."
  value       = aws_db_instance.postgres.port
}

output "rds_db_name" {
  description = "Initial database name."
  value       = aws_db_instance.postgres.db_name
}

output "rds_secret_arn" {
  description = "Secrets Manager ARN holding the RDS connection JSON. Password is not output."
  value       = aws_secretsmanager_secret.rds.arn
}

output "rds_kms_key_arn" {
  description = "KMS key used for RDS storage and the DB secret."
  value       = aws_kms_key.rds.arn
}

output "rds_security_group_id" {
  description = "Security group attached to RDS."
  value       = aws_security_group.rds.id
}
