# Terraform

Low-credit AWS layout for Nivaran AI Part 1.

```
infra/terraform/
├── bootstrap/          # S3 media bucket + SQS/DLQ starter; no NAT Gateway
├── envs/dev/           # main.tf, variables.tf, outputs.tf, terraform.tfvars.example
└── modules/
    ├── part1_core/     # KMS, S3 lifecycle, SQS+DLQ, RDS Postgres 16 + pgvector
    └── compute_ec2/    # Optional single EC2/Docker host
```

Copy `envs/dev/terraform.tfvars.example` to `terraform.tfvars` locally. `*.tfvars`, `*.tfstate*`, `tfplan`, and `.terraform/` are gitignored. Keep `.terraform.lock.hcl` so provider versions stay reproducible.

CI runs `terraform-plan.yml` only. Apply is manual.
