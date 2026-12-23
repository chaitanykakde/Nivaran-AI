# Re-exported module outputs.

output "ec2_public_ip" {
  description = "Public IPv4 of the instance."
  value       = module.compute_ec2.ec2_public_ip
}

output "ec2_instance_id" {
  description = "EC2 instance id."
  value       = module.compute_ec2.ec2_instance_id
}

output "ec2_security_group_id" {
  description = "Security group id attached to the instance."
  value       = module.compute_ec2.ec2_security_group_id
}

output "iam_instance_profile_arn" {
  description = "ARN of the IAM instance profile attached to the instance."
  value       = module.compute_ec2.iam_instance_profile_arn
}
