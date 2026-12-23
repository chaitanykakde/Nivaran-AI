# Workers

Async consumers for Part 1 handoff and Part 2 hooks.

## Scope

- Consume SQS `grievance.submitted`
- Forward-compatible hooks for Part 2 RAG, clustering, and SLA
- DLQ replay path

Local compose runs this worker against Postgres only. SQS is used when AWS env vars are set.

Worker implementation lands in `app/` in a later pass.
