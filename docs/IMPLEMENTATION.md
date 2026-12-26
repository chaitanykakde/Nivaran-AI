# Nivaran AI — Implementation Guide (Part 1 + AI intake)

How to run, test, and use the backend. For teammates and AI agents. Branch: `backend`.

## What exists
| Area | Path | State |
| --- | --- | --- |
| Shared contracts | `packages/contracts/nivaran_contracts` | enums, InboundEvent, API schemas, SQS envelope, SHA-256 tokens |
| DB schema + seed | `packages/seed-data` | PG16+pgvector DDL, idempotent `seed.py`, fixtures (30 cat / 20 dept / 16 taluka / 800 history) |
| WhatsApp adapter | `services/adapters/whatsapp` | parked, normalizes webhooks → InboundEvent (zero raw audio) |
| Intake API | `services/api` | FastAPI: intake lifecycle, PII firewall, guards, **AI analyze endpoint**, admin RBAC |
| Intake agent | `services/intake-agent/app` | LangGraph + real Gemini (Interactions API) + MockLLMClient |
| Part 2 workers | `services/workers` | SQS consumer + RAG/clustering/SLA/policy/outbox |

## Prerequisites
- Python 3.11–3.12. Create a venv and install: `pip install -e packages/contracts fastapi uvicorn pytest httpx langgraph "psycopg[binary]"` (and `boto3` for real SQS).
- **Local Postgres 16+ with pgvector** on `:5433` (or set `DATABASE_URL`). Seed it:
  ```bash
  DATABASE_URL="postgresql://nivaran:nivaran_dev_only@localhost:5433/nivaran" python packages/seed-data/seed.py
  ```
  Verify: `category_master`=30, `department_directory`=20, `talukas`=16, `grievance_history`=800.

## Environment (`.env`, never commit the real key)
```
LLM_PROVIDER=gemini
GEMINI_API_KEY=<your key>          # Google Generative Language, Interactions API
GEMINI_MODEL=gemini-3.5-flash-lite
NIVARAN_USE_AGENT=1                # route API classification through the LLM agent
DATABASE_URL=postgresql://nivaran:nivaran_dev_only@localhost:5433/nivaran
NIVARAN_SQS_URL=                   # set to publish confirms to real SQS (boto3)
OFFICER_API_TOKEN=                 # enables officer/admin endpoints (skeleton)
LANGFUSE_ENABLED=0                 # scrubbed tracing (0/1)
```
Note: the Gemini key used here calls the **Interactions API** (`/v1beta/interactions`, body `{"model","input"}`),
not the deprecated `generateContent`. `generateContent` returns 404 for this key.

## Run the API
```bash
NIVARAN_USE_AGENT=1 LLM_PROVIDER=gemini DATABASE_URL=postgresql://nivaran:nivaran_dev_only@localhost:5433/nivaran \
  python -m uvicorn main:app --app-dir services/api --host 127.0.0.1 --port 8000
```
Health: `GET /health`. With `NIVARAN_USE_AGENT` unset, the API runs fully offline on the deterministic keyword classifier (no DB/LLM).

## Endpoints
### Intake lifecycle (guest, `stream_token` capability auth)
- `POST /api/intake/session/start` → `{channel, message_id, text}` → draft + one-time `stream_token`, status, grouped questions.
- `POST /api/intake/session/{id}/reply?stream_token=…`, `PATCH /{id}/edit`, `POST /{id}/confirm` → `#GRV` + one-time `receipt_token` + `grievance.submitted`.
- `GET /api/grievances/{grv}` (public status), `POST /api/grievances/{grv}/feedback` (guest needs `receipt_token`; CONFIRM/DISPUTE).

### AI analyze endpoint (direct agent access)
```bash
curl -s -X POST http://localhost:8000/api/intake/agent/analyze \
  -H 'content-type: application/json' \
  -d '{"text":"Overflowing sewage near the market, my phone is 9876543210"}'
```
Returns: `mode` (llm_agent|deterministic), `category_id`, `category_label`, `department_id`, `urgency`,
`privacy_mode`, `anon_relay_token`, `confidence`, `human_review`, `sensitive`, `identity_hiding`,
`broad_location_taluka`, `questions`, `scrubbed_text` (PII → `[PHONE]`/`[ID_REF]`/`[ADDR_REF]`), `audit`.
Sensitive categories (C010/C017/C018/C026/C030) force `MASKED_RELAY` + `ANON-xxx` + `human_review`.

### Officer/Admin (RBAC skeleton — full JWT is Part 2)
Requires `OFFICER_API_TOKEN` + `Authorization: Bearer <token>`:
- `GET /api/admin/grievances/{grv}` (triage view), `POST /api/admin/grievances/{grv}/reopen` (DISPUTED → IN_REVIEW).

## Architecture (intake agent)
`parse_and_evaluate` (LLM, catalog-grounded, ID-locked) → `policy_gate` (sensitive/identity_hiding/auto-close
locks, confidence<0.85 → human review, D020 fallback, MASKED_RELAY+ANON) → `clarification_planner` (≤3 grouped
questions, 3-round cap) → `audit_builder` (AI_SYSTEM, zero PII). LangGraph `thread_id = draft_id`, MemorySaver or
Postgres checkpointer. `catalog.py` grounds on live Postgres; `catalog_static.py` loads fixtures offline.

## Tests
```bash
python -m pytest            # offline, deterministic (agent off, MockLLMClient)
```
DB-gated tests run when a seeded Postgres is reachable; otherwise they skip.

## AWS (ap-south-1, acct 661753830604, profile nivaran-dev)
- S3 `nivaran-ai-dev-media-525f08e6`, SQS `grievance-submitted` + `grievance-dlq` — applied (`infra/terraform/bootstrap`).
- RDS `nivaran-ai-dev-pg` (PG16.11) — provisioned (`infra/terraform/envs/dev`); its SG allows only the applier's IP.
  To reach it from a new host, add that host's `/32` to the RDS security group, then run `seed.py` with the
  Secrets Manager DSN (`nivaran-ai/dev/rds`). Publish to real SQS by setting `NIVARAN_SQS_URL`.

## Deferred / next
Cloud compute deploy (no target in the low-credit stack), real embedding provider for RAG, Langfuse live keys,
Flutter citizen intake (`apps/mobile`) is the live CloudFront UI.
