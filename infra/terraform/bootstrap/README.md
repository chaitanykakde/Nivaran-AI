# Terraform bootstrap

Low-credit Part 1 starter: one S3 media bucket, `grievance-submitted`, and `grievance-dlq`.

This stack does **not** create a NAT Gateway, RDS, ECS, or EC2.

## What it creates

- S3 bucket for optional draft/grievance media (`force_destroy` only when `env=dev`)
  - SSE-S3 (AES256)
  - Public access blocked
  - TLS-only bucket policy
  - Lifecycle: objects under `drafts/` expire after 1 day (zero-audio, 24h draft cleanup)
  - Random hex suffix so the bucket name is globally unique
- SQS DLQ `grievance-dlq` with 14-day retention and SQS-managed encryption
- SQS main queue `grievance-submitted` with 60s visibility timeout, SQS-managed encryption, and redrive to the DLQ after 3 receives

Raw Web/App audio must never be uploaded. `stream_token` and `receipt_token` stay out of this stack.

## Auth

Use the local AWS CLI profile. Do not put the profile name in shared `.tf` files.

```bash
export AWS_PROFILE=nivaran-dev
export AWS_REGION=ap-south-1
```

## Runbook

From the repo root:

```bash
cd infra/terraform/bootstrap

export AWS_PROFILE=nivaran-dev
export AWS_DEFAULT_REGION=ap-south-1

terraform init
terraform fmt
terraform validate
terraform plan -out=tfplan
```

Review the plan. Apply only after you confirm it:

```bash
terraform apply tfplan
terraform output
```

Destroy when you no longer need the dev bootstrap resources:

```bash
terraform destroy
```

When `env=dev`, `force_destroy` lets destroy empty the media bucket, including leftover objects.

Do not commit `.terraform/`, `*.tfstate*`, `tfplan`, or `*.tfvars`.
