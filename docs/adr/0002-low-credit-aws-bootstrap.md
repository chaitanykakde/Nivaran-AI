# ADR 0002: Low-credit AWS bootstrap

- Status: accepted
- Date: 2026-12-23

## Context

The AWS account is credit-constrained. A full Part 1 environment with RDS, NAT Gateway, and always-on compute would burn credit before the application exists.

## Decision

The first AWS stack is `infra/terraform/bootstrap` and contains only:

- one private S3 media bucket
- SQS `grievance-submitted`
- SQS `grievance-dlq`

No NAT Gateway, RDS, ECS, or EC2. Apply is manual. Local development uses Docker Compose instead of cloud Postgres.

## Consequences

- Developers can deploy queues and a media bucket without standing up a VPC tax.
- `part1_core` and `compute_ec2` remain later modules.
- Terraform state for bootstrap is local until a remote backend is added on purpose.
