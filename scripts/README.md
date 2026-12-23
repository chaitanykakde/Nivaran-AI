# Scripts

Local helpers. None of these call AWS unless you export credentials.

| Script | Purpose |
| --- | --- |
| `compose_up.sh` | Start local Postgres 16 + pgvector, API, and worker |
| `seed_db.sh` | Apply seed CSVs / SQL against local Postgres |
| `test_token_hash.sh` | Check that a sample token hashes with SHA-256 (64 hex chars) |

Copy `.env.example` to `.env` before running compose helpers.
