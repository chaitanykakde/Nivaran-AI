# SQL DDL and migrations

Placeholder for Part 1 schema.

When DDL is added, include:

```sql
-- Tokens: store SHA-256 hex digests only (64 chars). Never store raw tokens.
-- stream_token_hash  CHAR(64) NOT NULL
-- receipt_token_hash CHAR(64) NOT NULL

-- Audio: do not create columns or tables for raw Web/App audio blobs or URLs.
```

`00-enable-pgvector.sql` enables the `vector` extension for local Compose. Keep later DDL in numbered `.sql` files. Postgres ignores `README.md` and `.gitkeep` in `docker-entrypoint-initdb.d`.

Seed tables aligned to the synthetic CSVs:

- `department_directory` (`10-department_directory.sql`)
- `talukas` (`15-talukas.sql`)
- `category_master` (`20-category_master.sql`)
- `grievance_history` (`25-grievance_history.sql`) with nullable `embedding`

Live Part 1 tables (`intake_drafts`, `grievances`, `receipt_tokens`, `identity_vault`, `audit_logs`) stay unchanged.
