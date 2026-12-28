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

Keep the API, enrichment worker, and routing worker running together. With the API alone, filings are saved and the Addressal desk shows them under **Awaiting routing**. After routing they appear under the AI or human queue. Department desks show a case once that department receives a work order. Run the planner worker below when `NIVARAN_AGENT_WORKFLOW=1` so AI-lane cases can proceed.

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

### Release checks for incident handoffs and public demos

- The Addressal SLA watchlist shows delayed routing, planning, dispatch,
  department work, verification, and approval. An officer can requeue an
  overdue job using the existing event. An overdue Judge submission can
  move to manual Addressal review, which still requires approval.
- Set `NIVARAN_PUBLIC_DEMO_CASE_IDS` to a comma-separated list of approved
  synthetic grievance IDs. The public logs are empty by default. All
  members of a shared incident must be on that list before publishing it.
  Keep production trace visibility private in the observability provider.
- Builds leave credential prefill off by default. Set `DEMO_LOGINS=1`
  only for the synthetic deployment. Provision individual officer accounts
  in the pilot environment and retire any existing shared demo accounts
  before connecting real citizen records.
- Run `python scripts/benchmark_intake_channels.py --url http://127.0.0.1:8008`
  against an isolated API with real DeepSeek and Deepgram configuration.
  The benchmark creates drafts and measures text and synthesized-voice
  extraction without confirming or filing grievances.

### Daily official notice collector

Run the additive migrations against a local fixture PostgreSQL database, then
enable `NIVARAN_OFFICIAL_NOTICES=1` in the local API and enrichment/Planner
processes. The collector CLI checks for a numeric loopback database address.
Run these commands from the repository root with the existing backend virtual
environment and its packages installed.

```bash
export DATABASE_URL='postgresql://USER:PASSWORD@127.0.0.1:55433/nivaran_notices'
export PYTHONPATH="$PWD:$PWD/services/api"
.venv/bin/python packages/db/migrate.py
.venv/bin/python services/notice-collector/worker.py fixtures
.venv/bin/python services/notice-collector/worker.py serve
```

`fixtures` loads synthetic water rationing, transport fraud advisory, and
ration e-KYC notices, plus tender and scanned-PDF review fixtures. Running it
twice on the same IST day reuses unchanged content. The default `serve` mode
processes officer jobs and schedules one fixture sync per IST day from 06:00.
Uploads enter manual summary review in this offline mode. Use the Addressal
desk's **Official notices** panel to request a sync, view run IDs, or upload and
review a circular. Uploaded documents are downloadable only through the
authenticated desk endpoint.

For controlled source onboarding, `registry` seeds all D001–D020 mappings
disabled. Review the exact feed hosts, permitted talukas and allowed departments
before enabling any source row. The opt-in `serve --official` mode asks Gemini
3.8 Flash to research the sites using hosted Google Search and URL Context.
Gemini 3.6 Flash is the fallback. Set `NIVARAN_NOTICE_GEMINI_API_KEY` or
`GEMINI_API_KEY`. The collector stores only results with a matching official
tool citation, and new results enter notice review. Autonomous informational
resolution requires both source permission and a verified eligible notice.
Officer-reviewed uploads are advisory. Public trace access continues to use
`NIVARAN_PUBLIC_DEMO_CASE_IDS`.

To use direct DeepSeek hosted search for the collector, set
`NIVARAN_NOTICE_PROVIDER=deepseek` and `NIVARAN_NOTICE_DEEPSEEK_API_KEY`.
This setting applies only to notice research.

Run the offline notice suite with a migrated and seeded `nivaran_notices` fixture
database and a local API with the incident desks and agent workflow enabled:

```bash
export NIVARAN_NOTICE_TEST_DSN="$DATABASE_URL"
export NIVARAN_NOTICE_TEST_URL=http://127.0.0.1:8015
PYTHONPATH="$PYTHONPATH:$PWD/services/notice-collector" \
  .venv/bin/python -m pytest -q -s services/notice-collector/tests
```
