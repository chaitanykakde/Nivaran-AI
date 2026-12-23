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
