# Intake agent (LangGraph)

Single Part 1 intake agent.

## Scope

- One LangGraph agent for grievance intake
- Clarification loop of 2–3 rounds (`INTAKE_AGENT_MAX_CLARIFICATION_ROUNDS`)
- Postgres checkpointer hooks (same database as the API)

## Boundaries

- Consumes transcript and structured metadata from `services/api`
- Does not receive or store raw Web/App audio
- Does not depend on the WhatsApp adapter

Checkpointer wiring and graph definition land in `app/` in a later pass.
