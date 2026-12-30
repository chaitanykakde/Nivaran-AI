# Local system telemetry

Open the [Super Admin command center](http://127.0.0.1:18121/system-telemetry) with a local Super Admin account. The read-only role can use the same screen. Open the [citizen chat](http://127.0.0.1:18122/report) to test stage messages, draft actions and microphone review. Voice transcription returns to the composer. Sending the reviewed text is a separate action.

The local API uses port `18120`. To restart the local setup, use the existing loopback database and apply `98o-ai-usage-events.sql`. Start the API with `NIVARAN_DB_PERSIST=1` and your local citizen and officer JWT settings. Start the officer UI with `VITE_API_BASE=http://127.0.0.1:18120 npm --prefix apps/admin run dev -- --port 18121`. Start the citizen UI with `NIVARAN_LOCAL_API=http://127.0.0.1:18120 npm --prefix apps/web run dev -- --port 18122` (one command per terminal). The telemetry endpoints are under `/api/superadmin/telemetry`. The command center refreshes every 15 seconds when the tab is visible and auto-refresh is enabled.

## Cost and load definitions

- Set `NIVARAN_USAGE_PRICING_JSON` to a JSON object keyed by the billed provider and exact returned model ID. For each text model, supply `input`, `cached` and `output` in USD per million tokens. Embeddings use `input` alone. Speech models use `audio_minute` in USD per minute. Use the rates on your actual account, particularly for hosted DeepSeek, speech streaming tiers and Sarvam INR billing. The [DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/), [Gemini](https://ai.google.dev/gemini-api/docs/pricing), [Deepgram](https://deepgram.com/pricing) and [Sarvam](https://docs.sarvam.ai/api/getting-started/pricing) pages list vendor rates.
- Set `USD_TO_INR` to the exchange rate you want applied to new observations. Missing unit prices, exchange rates, token counts and audio duration appear as unavailable. Estimated spend covers rows with enough billing inputs. Deterministic stages and cached embeddings incur zero provider spend.
- Incident-only model spend is allocated evenly across the incident's current non-historical members when calculating average cost per grievance. Resolution latency is submission to recorded resolution and can include time spent waiting for field work. The run table's stage time sums measured calls, which can overlap.
- Queue depth and failed jobs refer to the database outbox. Recorded fallback and recovered 429 counts cover the instrumented calls. The best-effort recording queue is bounded. Its drops and upstream queue DLQs are outside the displayed counters.
- Short-circuit savings use the average priced Planner or Judge call in the selected window. SLA scans have no assumed avoided provider cost. Fixture and browser tests do not populate the live dashboard with provider charges.

## Files

- Schema and persistence — `packages/seed-data/sql/98o-ai-usage-events.sql`, `packages/catalog/nivaran_catalog/usage.py`
- Provider integration — `packages/catalog/nivaran_catalog/deepseek_client.py`, `packages/catalog/nivaran_catalog/gemini_failover.py`, `agents/provider.py`, `agents/vision.py`, `services/api/domain/goal_llm.py`, `services/api/domain/deepgram_speech.py`, `services/api/routers/speech.py`, `services/workers/embeddings.py`, `services/enrichment-worker/enrichment_pipeline.py`, `services/planner-worker/worker.py`, `services/judge-worker/worker.py`, `services/notice-collector/deepseek_search.py`, `services/notice-collector/gemini.py`
- Deterministic stages — `services/tools/policy.py`, `services/sla-watchdog/worker.py` and the Judge pre-check in `services/judge-worker/worker.py`
- Private API and tests — `services/api/main.py`, `services/api/routers/superadmin_telemetry.py`, `services/api/tests/test_superadmin_telemetry.py`, `.env.example`
- Super Admin — `apps/admin/src/App.tsx`, `apps/admin/src/components/Layout.tsx`, `apps/admin/src/components/telemetry/Primitives.tsx`, `apps/admin/src/pages/SystemTelemetry.tsx`, `apps/admin/src/pages/system-telemetry.css`
- Citizen chat — `apps/web/src/Report.tsx`, `apps/web/src/useDictation.ts`, `apps/web/src/components/ui/AIChat.tsx`, `apps/web/src/components/ui/ai-chat.css`, `apps/web/package.json`, `apps/web/package-lock.json`, `apps/web/tests/citizen.spec.ts`
