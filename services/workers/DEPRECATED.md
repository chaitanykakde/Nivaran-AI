# Deprecated worker entrypoint

Production Component 2 now lives in `services/enrichment-worker`.
`services/workers` remains for pure helpers (`embeddings.py`, `outbox.py`,
`sla.py`) and the existing offline unit suite.

Do not ACK SQS messages when Postgres is unreachable.
