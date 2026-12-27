# Module: part1_core

Low-credit RDS Postgres 16 for Part 1.

## Resources

- Customer-managed KMS key
- Secrets Manager secret with the RDS connection JSON
- Security group scoped to `allowed_cidr`
- Single-AZ `db.t4g.micro` Postgres 16, encrypted gp3 storage
- Default VPC subnets; no NAT Gateway; no Multi-AZ

`publicly_accessible` is on in dev so a laptop can apply DDL and seed without a bastion. Access is still limited to `allowed_cidr`.

Enable `pgvector` after the instance is available:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```
