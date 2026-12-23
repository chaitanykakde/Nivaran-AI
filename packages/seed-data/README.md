# Seed data

Master data and database specs for local and deployed environments.

## Contents

- `fixtures/` — canonical synthetic CSVs (`C001`–`C030`, `D001`–`D020`, 800 history rows)
- `csv/` — source drop of the same synthetic dataset
- `loader.py` / `seed.py` — offline validation and idempotent DB upserts
- `sql/` — DDL and migration scripts

## Database rules (enforce in DDL)

- No table, column, or object-store pointer for raw Web/App audio
- `stream_token` stored only as `stream_token_hash` (SHA-256)
- `receipt_token` stored only as `receipt_token_hash` (SHA-256)
- Unique indexes on the hash columns; never log or select raw tokens from the database

Hot-swap loaders should replace lookup rows without rewriting grievance history.

## Seed from S3

Dev fixtures are stored at `s3://nivaran-ai-dev-media-4a865b92/seed-data/fixtures/`.

```bash
python packages/seed-data/seed.py \
  --apply-ddl \
  --source s3://nivaran-ai-dev-media-4a865b92/seed-data/fixtures/ \
  --database-url "$DATABASE_URL"
```

The seeder is idempotent. A successful load reports 20 departments, 30 categories, and 800 history rows.
