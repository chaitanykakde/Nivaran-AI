# Shared contracts

Source of truth for clients, API, workers, and the parked WhatsApp adapter.

## Contents

- `openapi/` — OpenAPI documents for Part 1 HTTP
- `schemas/` — JSON schemas for intake payloads, receipts, and events
- `enums/` — category codes `C001`–`C030`, department codes `D001`–`D020`, `status`, `privacy_mode`

## Token and audio contracts

- Payloads may carry transcript text. They must not carry raw Web/App audio.
- `stream_token` and `receipt_token` appear in client responses only. Persistence specs use SHA-256 hashes (`stream_token_hash`, `receipt_token_hash`).

Schema files are added in a later pass. Keep enums stable once published.
