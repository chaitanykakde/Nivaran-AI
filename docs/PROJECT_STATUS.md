# Nivaran AI — Project Status (Part 1 complete + Part 2 core, LIVE)

Branch `backend` @ `522b00b` (pushed). AWS ap-south-1 / acct 661753830604 / profile nivaran-dev.
**Live API:** http://13.206.80.30:8000 · **153 offline tests pass.**

## Status against the Part 1 blueprint (7 components)

| # | Blueprint component | Status | Where |
|---|---|---|---|
| 1 | **Edge & Client Channels** (Web/App + WhatsApp-ready) | ✅ Done (adapter) / clients deferred | `packages/contracts` (`InboundEvent`), `services/adapters/whatsapp` (parked, zero raw audio) |
| 2 | **API Gateway & Ingress** (auth, guards, rate limits) | ✅ Done | `services/api/guards` (stream_token, idempotency, receipt, RBAC skeleton) |
| 3 | **Application & Session API** (FastAPI lifecycle) | ✅ Live | `services/api/routers` — start→reply→edit→confirm→status→feedback + `/api/intake/agent/analyze` + `/api/admin/*` |
| 4 | **Media (S3) & Deterministic Privacy Firewall** | ✅ Firewall done / S3 bucket live, presign deferred | `services/api/security` (`[PHONE]/[ID_REF]/[ADDR_REF]`, blind relay, KMS vault iface); S3 `nivaran-ai-dev-media-525f08e6` |
| 5 | **Intake Orchestration** (1 LangGraph agent + PG checkpointer) | ✅ Live | `services/intake-agent` — real Gemini (Interactions API, `gemini-3.5-flash-lite`), parse→policy→clarify→audit, thread_id=draft_id |
| 6 | **Optimized DB Schema** (RDS PG16 + pgvector) | ✅ Live & seeded | `packages/seed-data`; RDS `nivaran-ai-dev-pg` (30 cat / 20 dept / 16 taluka / 800 history; `grievance_history.embedding` backfilled) |
| 7 | **Async Handoff (SQS+DLQ), Observability, Terraform IaC** | ✅ Live | SQS `grievance-submitted`+`grievance-dlq`; env-gated Langfuse; `infra/terraform/*` |

## Part 2 (downstream) — core built & live
`services/workers`: idempotent SQS consumer (DLQ-safe) → **policy gate** (locks C010/C017/C018/C026/C030 → human review, never auto-close) → **RAG** (pgvector top-5 precedents, live) → **3-factor clustering** (`#INC`, preserves each `#GRV`) → **SLA scoring** → **safe outbox** (`is_real_contact=false` blocks external sends) → **AI_SYSTEM audit** (zero raw PII).

## Deployment (live on AWS EC2)
- EC2 `i-055611921a41c2d79` (t3.micro, AL2023, IMDSv2, encrypted EBS, scoped IAM, EC2→RDS SG rule).
- Docker: multi-stage image (API + worker), `infra/docker/compose.ec2.yml`, `deploy.sh` (fail-fast on missing env).
- CI/CD: `.github/workflows/deploy-backend.yml` (pytest gate → OIDC/SSH deploy → health+worker smoke).
- Containers: `nivaran-api` (healthy, :8000), `nivaran-worker` (consuming `grievance-submitted` via IAM role).

## Live evidence
- `GET /health` → `{"status":"ok","part":1}` (public).
- Full cloud E2E: `start→reply→edit→confirm` → `GRV-2026-000003` persisted in RDS + one-time receipt + 6 zero-PII `audit_logs` rows → real SQS message → **worker processed** (`INC-2026-000002`, outbox sandboxed, **RAG precedents=5**: GRV-00401/00271/00369/00275/00521).
- Officer RBAC: DISPUTE → `/api/admin/.../reopen` → IN_REVIEW.

## Security & privacy invariants (enforced)
Zero raw audio stored; `stream_token`/`receipt_token` stored only as SHA-256 hashes; deterministic PII scrub before any LLM/trace; sensitive/identity-hiding categories forced to `MASKED_RELAY` + `ANON-xxx`; sandbox outbox blocks real sends (`is_real_contact=false`). Secrets live in gitignored `.env` / Secrets Manager (never committed).

## Known limitations
- Embeddings use a deterministic feature-hashing provider (the provisioned Gemini key has no embedding models); a neural adapter is wired for a capable key.
- No TLS/domain yet (plain `:8000`); no AWS OIDC role yet (CI deploy needs SSH secrets); EC2 is billable and running.

## Remaining
`apps/web` (Next.js PWA) + `apps/mobile` (Flutter) clients; optional TLS/reverse-proxy, AWS OIDC for CI, real embedding key, S3 pre-signed upload endpoint.

## Quick ops
- Deploy: push to `backend` (CI) or `ssh ec2-user@13.206.80.30 /opt/nivaran/infra/docker/deploy.sh`.
- Re-seed / backfill: `python packages/seed-data/seed.py`; `python services/workers/backfill_embeddings.py`.
- Pause billing: `terraform -chdir=infra/terraform/envs/dev-ec2 destroy`.
