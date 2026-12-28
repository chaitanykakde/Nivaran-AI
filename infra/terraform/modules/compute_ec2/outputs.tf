# Outputs for the EC2 Docker host.

output "ec2_public_ip" {
  description = "Public IPv4 of the instance (SSH + app target)."
  value       = aws_instance.ec2.public_ip
}

output "ec2_instance_id" {
  description = "EC2 instance id."
  value       = aws_instance.ec2.id
}

output "ec2_security_group_id" {
  description = "Security group id attached to the instance."
  value       = aws_security_group.ec2.id
}

output "iam_instance_profile_arn" {
  description = "ARN of the IAM instance profile attached to the instance."
  value       = aws_iam_instance_profile.ec2.arn
}

output "iam_role_name" {
  description = "Name of the application role attached to the instance."
  value       = aws_iam_role.ec2.name
}
