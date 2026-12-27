# AWS RDS runbook (dev)

Low-credit Part 1 Postgres for `nivaran-dev` in `ap-south-1`.

This stack creates:

- Customer-managed KMS key and alias `alias/nivaran-ai-dev-rds`
- Single-AZ `db.t4g.micro` Postgres 16, encrypted gp3 storage
- Security group scoped to `allowed_cidr`
- Secrets Manager secret `nivaran-ai/dev/rds`

It does **not** create a NAT Gateway, Multi-AZ replica, or EC2 host. Dev RDS is publicly reachable so a laptop can apply DDL and seed. Access is still limited to the CIDR in local `terraform.tfvars`.

## Prerequisites

- Bootstrap stack already applied (`docs/aws-bootstrap.md`)
- Terraform >= 1.6 and AWS CLI
- Local `infra/terraform/envs/dev/terraform.tfvars` with your current public IP as `/32`

```bash
export AWS_PROFILE=nivaran-dev
export AWS_DEFAULT_REGION=ap-south-1
aws sts get-caller-identity
curl -s https://ifconfig.me; echo
```

## Plan and apply

```bash
cd infra/terraform/envs/dev
cp terraform.tfvars.example terraform.tfvars   # first time only
# set allowed_cidr to YOUR.IP.ADDR.ESS/32
terraform init
terraform plan -out=tfplan
# Apply only after you review the plan:
terraform apply tfplan
terraform output
```

## Retrieve the connection secret

The password is never a Terraform output. Read it from Secrets Manager:

```bash
aws secretsmanager get-secret-value \
  --secret-id nivaran-ai/dev/rds \
  --query SecretString \
  --output text
```

Use `sslmode=require` when connecting from a laptop.

## Schema and seed

Fixtures live at `s3://<media-bucket>/seed-data/fixtures/`.

```bash
# from the repo root, with DATABASE_URL pointing at RDS
python packages/seed-data/seed.py \
  --apply-ddl \
  --source s3://nivaran-ai-dev-media-4a865b92/seed-data/fixtures/
```

Re-running the seeder is safe. Expected catalog counts: 20 departments, 30 categories, 800 history rows.

## If your public IP changes

Update `allowed_cidr` in local `terraform.tfvars`, then plan and apply again. The old `/32` will stop working until that apply finishes.

## Files that stay local

Never commit `.env`, `*.tfvars`, `*.tfstate*`, `tfplan`, or `.terraform/`.
