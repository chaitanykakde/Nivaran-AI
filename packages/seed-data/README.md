# Seed data

Master data and database specs for local and deployed environments.

## Contents

- `csv/` — master CSVs (categories `C001`–`C030`, departments `D001`–`D020`, and related lookups)
- `loaders/` — hot-swap loader specs
- `sql/` — DDL and migration scripts

## Database rules (enforce in DDL)

- No table, column, or object-store pointer for raw Web/App audio
- `stream_token` stored only as `stream_token_hash` (SHA-256)
- `receipt_token` stored only as `receipt_token_hash` (SHA-256)
- Unique indexes on the hash columns; never log or select raw tokens from the database

Hot-swap loaders should replace lookup rows without rewriting grievance history.
