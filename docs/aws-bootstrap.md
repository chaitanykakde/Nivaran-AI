# AWS bootstrap runbook

This runbook deploys the low-credit Part 1 starter in `infra/terraform/bootstrap`.

The stack creates:

- S3 media bucket with a random hex suffix
- SQS queue `grievance-submitted`
- SQS dead-letter queue `grievance-dlq`

It does **not** create a NAT Gateway, RDS, ECS, or EC2.

## Prerequisites

- Terraform >= 1.6
- AWS CLI
- A named profile with permission to create S3 and SQS resources

Example profile used in this project: `nivaran-dev` in `ap-south-1`.

Do not hardcode the profile name in shared `.tf` files. Pass it through the environment.

## Authenticate

```bash
export AWS_PROFILE=nivaran-dev
export AWS_DEFAULT_REGION=ap-south-1
aws sts get-caller-identity
```

## Plan

```bash
cd infra/terraform/bootstrap
terraform init
terraform fmt
terraform validate
terraform plan -out=tfplan
```

Review the plan before apply. A fresh bootstrap plan should add the bucket, bucket security settings, both queues, and the random suffix. It should not add compute or network gateways.

## Apply

Apply only after the plan looks right:

```bash
terraform apply tfplan
terraform output
```

Copy the outputs into local `.env`:

```bash
S3_BUCKET=<s3_media_bucket>
SQS_GRIEVANCE_SUBMITTED_URL=<sqs_queue_url>
SQS_GRIEVANCE_DLQ_URL=<sqs_dlq_url>
```

## Verify

```bash
aws s3api get-bucket-encryption --bucket "$(terraform output -raw s3_media_bucket)"
aws s3api get-public-access-block --bucket "$(terraform output -raw s3_media_bucket)"
aws s3api get-bucket-lifecycle-configuration --bucket "$(terraform output -raw s3_media_bucket)"
aws sqs get-queue-attributes \
  --queue-url "$(terraform output -raw sqs_queue_url)" \
  --attribute-names VisibilityTimeout RedrivePolicy SqsManagedSseEnabled
```

Expected:

- AES256 bucket encryption
- all four public-access-block flags enabled
- `drafts/` expiration after 1 day
- visibility timeout `60`
- redrive to `grievance-dlq` with `maxReceiveCount` 3

## Destroy

```bash
terraform destroy
```

In `dev`, the media bucket uses `force_destroy`, so leftover objects are deleted with the bucket.

## Files that stay local

Never commit:

- `.env`
- `*.tfvars`
- `*.tfstate*`
- `tfplan`
- `.terraform/`

Commit `.terraform.lock.hcl` so provider versions stay reproducible.
