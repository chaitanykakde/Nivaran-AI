# Local development

Local work uses Docker Compose. It does not need AWS credentials.

## Prerequisites

- Docker Desktop
- A copy of `.env.example` as `.env`

Terraform and the AWS CLI are only required for the bootstrap runbook.

## Start the stack

```bash
cp .env.example .env
docker compose up --build
```

Or:

```bash
./scripts/compose_up.sh
```

## Default ports

| Service | Host | Container |
| --- | --- | --- |
| API | `8000` | `8000` |
| Postgres | `5433` | `5432` |

Postgres is published on **5433** because a local PostgreSQL install often already occupies 5432. Override with `POSTGRES_PORT` if needed.

## What Compose starts

- `pgvector/pgvector:pg16`
- API placeholder with `GET /health`
- Worker placeholder that logs and sleeps

On first start, `packages/seed-data/sql/00-enable-pgvector.sql` enables the `vector` extension.

## Health checks

```bash
curl http://localhost:8000/health
docker compose ps
```

Expected API body:

```json
{"status":"ok","service":"api","part":1}
```

## Helper scripts

| Script | Purpose |
| --- | --- |
| `scripts/compose_up.sh` | Start Compose after checking `.env` and the Postgres host port |
| `scripts/test_token_hash.sh` | Show that tokens must be stored as SHA-256 hex |
| `scripts/seed_db.sh` | Placeholder for later CSV/SQL seed loading |

## Stop and reset

```bash
docker compose down
```

To also delete the local database volume:

```bash
docker compose down -v
```

Init SQL runs only on an empty volume. After adding new files under `packages/seed-data/sql/`, reset with `docker compose down -v` if you need those scripts to run again.

## Environment file

`.env` is gitignored. Keep secrets and deployed AWS resource names there, not in `.env.example`. Prefer `AWS_PROFILE` over long-lived access keys.
