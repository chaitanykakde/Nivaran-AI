# API (FastAPI)

Part 1 HTTP surface for grievance intake.

## Planned endpoints

- `start`, `reply`, `edit`, `confirm`, `status`, `feedback`
- PII scrubber
- Token guards for `stream_token` and `receipt_token`

## Storage rules

- Never accept or store raw Web/App audio.
- Persist `stream_token` and `receipt_token` as SHA-256 hashes only.
- Compare inbound tokens by hashing, then matching the stored digest.

Shared request/response shapes live in `packages/contracts`. The intake loop is owned by `services/intake-agent`.

App code lands in `app/` in a later pass.
