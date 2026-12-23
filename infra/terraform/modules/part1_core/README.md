# Module: part1_core

Part 1 AWS core, sized for a low-credit account.

## Planned resources

- KMS vault key
- S3 bucket with lifecycle rules (transcripts, receipts, attachments — **no raw Web/App audio**)
- SQS `grievance.submitted` + DLQ
- RDS Postgres 16 with `pgvector`

## Constraints

- No NAT Gateway
- RDS in a public-or-minimal network layout until a later, reviewed change
- Token columns remain hashes; Terraform must not introduce secret material into state outputs

Implementation (`main.tf`, `variables.tf`, `outputs.tf`) lands in a later pass.
