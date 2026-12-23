# Services

Backend, agents, workers, and channel adapters.

- `api/` — FastAPI intake API
- `intake-agent/` — LangGraph intake agent
- `workers/` — SQS consumers and DLQ replay
- `adapters/whatsapp/` — parked Part 2+ hook; not on the Part 1 critical path

Shared payload shapes come from `packages/contracts`.
