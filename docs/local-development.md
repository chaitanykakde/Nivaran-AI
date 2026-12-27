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

## Dual-role officer desks

Use an isolated local PostgreSQL database with pgvector. The desks are enabled
with `NIVARAN_INCIDENT_DESKS=1` in the API and workers. Use a loopback
`DATABASE_URL` and run the migrations before enabling the desks.

```bash
python packages/db/migrate.py
SEED_INCLUDE_HISTORY=0 DEMO_ACCOUNTS_ENABLED=1 python packages/seed-data/seed.py
```

For a local API, set `NIVARAN_DB_PERSIST=1`, `STORAGE_BACKEND=local`,
`LOCAL_UPLOAD_DIR`, `LLM_PROVIDER=mock`, `LANGFUSE_ENABLED=0`, separate local
`OFFICER_JWT_SECRET` and `CITIZEN_JWT_SECRET` values, and
`CORS_ALLOW_ORIGINS=http://127.0.0.1:5173`. Start the API from the repository
root with `PYTHONPATH=services/api python -m uvicorn main:app --host 127.0.0.1`.

To process newly filed grievances locally, start these workers in separate
terminals with the same loopback database and incident flag:

```bash
NIVARAN_LOCAL_SUBMISSION_OUTBOX=1 EMBEDDING_PROVIDER=mock python services/enrichment-worker/worker.py
python services/routing-worker/worker.py
```

Run `python services/resolution-worker/worker.py` for a resolution batch.
The authorized synthetic directory action requires `DEMO_RESOLUTION_ENABLED=1`
and a recorded authorization for the fixture.

From `apps/admin`, run
`VITE_API_BASE=http://127.0.0.1:8000 VITE_AUTO_LOGIN=false npm run dev -- --host 127.0.0.1`.
Both demo officers use the local fixture password `nivaran_officer_dev_only`.

| Desk | URL | Account |
| --- | --- | --- |
| Addressal Officer | http://127.0.0.1:5173/addressal/queue | `resolver` |
| Department Resolver Officer | http://127.0.0.1:5173/resolver/work-orders | `officer.d002` |

The incident integration tests write synthetic rows. To run them, set
`NIVARAN_DESK_TEST_URL` to the loopback API,
`NIVARAN_DESK_TEST_DSN` to the loopback fixture database named `nivaran_desk`,
and `NIVARAN_DESK_TEST_SIGNING_KEY` to the fixture API's officer signing key.
Run `python -m pytest services/api/tests/test_incident_desks_live.py`.

### Two-agent verification

Apply the additive migrations to the existing local database. Enable
`NIVARAN_AGENT_WORKFLOW=1` alongside `NIVARAN_INCIDENT_DESKS=1`. Install Pillow
in the local Python environment for photo fingerprints and JPEG preparation.
Use a loopback database and `STORAGE_BACKEND=local` with the same upload
directory for FastAPI and the judge worker.

Run the enrichment, routing and SLA workers with the same flags. The planner
and judge entry points poll their respective queues. Set `NIVARAN_AGENT_WORKER_ONCE=1` for a single claim.

```bash
export PYTHONPATH="$PWD:$PWD/services/api"
python services/planner-worker/worker.py
python services/judge-worker/worker.py
```

Use `NIVARAN_PLANNER_MODEL` and `NIVARAN_JUDGE_MODEL` to pin DeepSeek text model IDs. Set `DEEPSEEK_VISION_MODEL` only to an image-capable model served by the configured DeepSeek endpoint.
The workers accept injected fixtures in tests. Keep production credentials
out of fixture environments and use synthetic content for provider benchmarks.

Planner jobs carry an incident round and workflow version. Verification jobs
also carry an order submission version. Workers release database locks during
model inference and revalidate those versions, the takeover fence, and the
outbox lease before applying a result. The watchdog evaluates deadlines
independently of both agents.
