# Nivaran AI — local development (copy to .env; never commit .env)
# Part 1 is Web/App-first. WhatsApp adapter vars are reserved for Part 2+.

# --- Runtime ---
NIVARAN_ENV=dev
LOG_LEVEL=INFO

# --- API ---
API_HOST=0.0.0.0
API_PORT=8000
API_PUBLIC_BASE_URL=http://localhost:8000

# --- Postgres 16 + pgvector (local compose; no AWS charges) ---
POSTGRES_HOST=localhost
# Host port 5433 maps to container 5432. Use 5433 because this machine already runs Postgres on 5432.
POSTGRES_PORT=5433
POSTGRES_DB=nivaran
POSTGRES_USER=nivaran
POSTGRES_PASSWORD=nivaran_dev_only
DATABASE_URL=postgresql+psycopg://nivaran:nivaran_dev_only@localhost:5433/nivaran

# --- Token guards ---
# stream_token and receipt_token MUST be stored as SHA-256 hashes only.
# Never persist raw tokens or raw Web/App audio.
TOKEN_HASH_ALG=sha256

# --- Server-side Deepgram STT/TTS (Web/App) ---
# The browser records a short clip and posts it to /api/speech/stt.
# The API transcribes with Deepgram and discards the audio. Never store raw audio.
# Keep this key on the server only; do not put it in the web/mobile client.
DEEPGRAM_API_KEY=

# --- AWS (leave empty for local-only work) ---
# Prefer a named CLI profile over long-lived access keys.
AWS_PROFILE=nivaran-dev
AWS_REGION=ap-south-1
AWS_DEFAULT_REGION=ap-south-1
NIVARAN_REVERSE_GEOCODING=0
# Optional privately operated or contracted Nominatim endpoint for citizen GPS.
NIVARAN_NOMINATIM_URL=
NIVARAN_AMAZON_LOCATION_FALLBACK=1
# Select google to display attributed geocoding suggestions without retaining the result.
NIVARAN_GEOCODER=
NIVARAN_GOOGLE_GEOCODING_CREDENTIALS_FILE=
NIVARAN_GOOGLE_GEOCODING_SSM_PARAMETER=
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET=
SQS_GRIEVANCE_SUBMITTED_URL=
SQS_GRIEVANCE_DLQ_URL=
SQS_ROUTE_READY_URL=
SQS_ROUTE_READY_DLQ_URL=
REDIS_URL=
PGBOUNCER=0
EMBEDDING_REQUIRE_NEURAL=0
EMBEDDING_VERSION=gemini-embedding-001-v1
RAG_SIMILARITY_FLOOR=
SUPERADMIN_DATABASE_URL=
KMS_VAULT_KEY_ID=

# --- Intake agent ---
INTAKE_AGENT_MAX_CLARIFICATION_ROUNDS=3
LANGGRAPH_CHECKPOINT_DSN=postgresql+psycopg://nivaran:nivaran_dev_only@localhost:5433/nivaran

# --- WhatsApp adapter (parked; Part 2+; not required for Part 1) ---
WHATSAPP_ENABLED=false
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_APP_SECRET=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_ACCESS_TOKEN=
# Server-side STT for WhatsApp is deferred to a later phase.
WHATSAPP_SERVER_STT_ENABLED=false

# --- LLM intake agent (Component 3) ---
# Provider: deepseek | gemini | openai_compat | mock. Cloud/integration default: deepseek.
# DeepSeek is primary. Gemini is the fallback when DeepSeek is missing or fails.
LLM_PROVIDER=mock
# DeepSeek via The Hive OpenAI-compatible gateway. Put the REAL Hive secret in .env ONLY.
# Official DeepSeek also works: DEEPSEEK_BASE_URL=https://api.deepseek.com and DEEPSEEK_MODEL=deepseek-v4-pro
DEEPSEEK_API_KEY=
DEEPSEEK_API_KEY_BACKUP=
DEEPSEEK_API_KEYS=
DEEPSEEK_BASE_URL=https://api-cdn.thehive.ai/api/v3
DEEPSEEK_MODEL=deepseek-ai/deepseek-v4.1-flash-1214
# 0 keeps thinking off so intake/drafter stay on bounded JSON latency.
DEEPSEEK_THINKING=0
# Gemini remains configured for LLM fallback and for neural embeddings.
# Failover: if the first key is quota-limited or failing, the next key is tried.
GEMINI_API_KEY=
GEMINI_API_KEY_BACKUP=
GEMINI_API_KEYS=
GOOGLE_API_KEY=
# Flash / Flash-Lite model served via the Interactions API.
GEMINI_MODEL=gemini-3.5-flash-lite
# 1 checks each grievance photo against the reported issue and rejects a clear mismatch.
# Leave blank to enable the check whenever a Gemini key is set. 0 turns it off.
PHOTO_RELEVANCE_CHECK=
GEMINI_VISION_MODEL=
# Route FastAPI intake (start/reply/edit/confirm) through the LangGraph agent (needs catalog DB + LLM):
NIVARAN_USE_AGENT=0
# Local attachment storage. Keep STORAGE_BACKEND=local until S3 is explicitly enabled.
STORAGE_BACKEND=local
LOCAL_UPLOAD_DIR=.local_uploads
# Optional Langfuse (PII-scrubbed traces); leave blank to disable:
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com

# --- Real SQS publisher (Component 4 handoff) ---
# When set, confirm publishes to real SQS via boto3; else in-memory (offline/tests).
NIVARAN_SQS_URL=
SQS_GRIEVANCE_SUBMITTED_URL=

# --- Officer/Admin RBAC ---
OFFICER_API_TOKEN=
NIVARAN_ALLOW_LEGACY_OFFICER_TOKEN=0
NIVARAN_INCIDENT_DESKS=0
NIVARAN_AGENT_WORKFLOW=0
# Sidecar policy registry only; runtime/case application is a later phase.
NIVARAN_POLICY_UPDATES=0
# Enable runtime catalog/intake/case integration only after additive migrations.
NIVARAN_POLICY_RUNTIME=0
NIVARAN_AUTONOMOUS_WORK_ORDER_CLOSURE=0
NIVARAN_PLANNER_MODEL=
NIVARAN_JUDGE_MODEL=
DEEPSEEK_VISION_MODEL=
OFFICER_JWT_SECRET=
OFFICER_SEED_PASSWORD=nivaran_officer_dev_only
# Testing only: 1 makes the seed (re)set resolver, superadmin_readonly and a demo citizen.
DEMO_ACCOUNTS_ENABLED=0
# Explicit synthetic grievance IDs only. Public AI logs are empty by default.
NIVARAN_PUBLIC_DEMO_CASE_IDS=
# Hackathon demo only: expose redacted telemetry for every filed case in this database.
NIVARAN_TELEMETRY_PUBLISH_ALL_TEST_CASES=0
# Explicitly verified synthetic IDs eligible for full evaluator detail.
NIVARAN_TELEMETRY_UNMASK_SYNTHETIC_IDS=
# Testing only, needs the switch above: also open protected cases under their GRV number.
# Must be 0 before real citizens file.
NIVARAN_TELEMETRY_UNMASK_TEST_CASES=0
DEMO_CITIZEN_EMAIL=citizen@example.test
DEMO_CITIZEN_PASSWORD=NivaranTest123
NIVARAN_ALLOW_INMEMORY=1

# --- Citizen auth (registered citizens: signup/login/reset) ---
# Separate signing secret from the officer token — scopes must never mix.
CITIZEN_JWT_SECRET=
CITIZEN_JWT_TTL_SECONDS=7200
CITIZEN_RESET_TTL_MINUTES=30
CITIZEN_VERIFY_TTL_HOURS=24
CITIZEN_AUTH_RATE_PER_MIN=30

# --- Part 2 workers ---
WORKER_SQS_ENABLED=0
EMBEDDING_PROVIDER=mock

# --- Langfuse observability (scrubbed; zero raw PII) ---
LANGFUSE_ENABLED=0

# Transactional citizen status email (server-side only)
CITIZEN_EMAIL_ENABLED=0
BREVO_API_KEY=
BREVO_SENDER_EMAIL=
BREVO_SENDER_NAME=Nivaran AI
CITIZEN_PUBLIC_URL=https://your-citizen-site.example
# Set to 0 for a fresh operational database: keep catalogs, omit historical cases.
SEED_INCLUDE_HISTORY=0

# Independent notice collector and its database-only integrations.
NIVARAN_OFFICIAL_NOTICES=0
NIVARAN_NOTICE_MODEL=gemini-3.8-flash
# Optional collector-only credential. Otherwise the collector uses GEMINI_API_KEY.
NIVARAN_NOTICE_GEMINI_API_KEY=
# Direct DeepSeek hosted web search for the collector. Hive keys are not reused.
NIVARAN_NOTICE_PROVIDER=gemini
NIVARAN_NOTICE_DEEPSEEK_API_KEY=

# Optional officer map preview. Use a browser key restricted to the admin origin and Maps Embed API.
VITE_GOOGLE_MAPS_EMBED_KEY=

# Durable duty/supervisor/senior ownership and in-app notifications (requires policy runtime).
NIVARAN_ESCALATION=0

# Recover confirmed submissions and deliver private missing-reply reminders.
NIVARAN_DURABLE_INTAKE=0

# Task-level ownership review and conservative evidence similarity checks.
NIVARAN_WORKFLOW_REVIEW=0

# Model request budgets include API-key failover; planner/judge remain below the 60s job lease.
NIVARAN_PLANNER_TIMEOUT_S=20
NIVARAN_JUDGE_TIMEOUT_S=20
# Shared across all model/tool turns in one citizen message (maximum 45 seconds).
NIVARAN_INTAKE_TURN_TIMEOUT_S=40

# Collector-only deployment guard. Must match DATABASE_URL and current_database().
# Start with: python services/notice-collector/worker.py serve --official --deployment
# Never enable unverified sources or use fixture jobs on the application database.
NIVARAN_NOTICE_TARGET_DATABASE=
# Separate read-only reference browsing from the protected intake-operation budget.
RATE_LIMIT_PER_MIN=1000
REFERENCE_RATE_LIMIT_PER_MIN=240
TELEMETRY_RATE_LIMIT_PER_MIN=1000

# Local System Telemetry. Use actual unit rates for your account and exact model ID.
# Token rates are USD per million; audio_minute is USD per minute.
NIVARAN_USAGE_TELEMETRY=1
NIVARAN_USAGE_PRICING_JSON='{}'
USD_TO_INR=
