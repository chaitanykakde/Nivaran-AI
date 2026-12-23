# API notes

`services/api` is the Part 1 FastAPI surface. Shared request and response shapes belong in `packages/contracts`.

The current process only exposes a health check:

```http
GET /health
```

```json
{"status":"ok","service":"api","part":1}
```

## Planned intake endpoints

| Action | Purpose |
| --- | --- |
| `start` | Open a guest or logged-in intake session |
| `reply` | Send the next citizen transcript or text turn |
| `edit` | Correct a draft field before confirm |
| `confirm` | Lock the grievance and emit `grievance.submitted` |
| `status` | Read receipt/status with a hashed token guard |
| `feedback` | Capture post-resolution feedback |

## Cross-cutting requirements

- PII scrubber on inbound text
- Token guards for `stream_token` and `receipt_token`
- No raw Web/App audio upload
- Clarification loop of 2–3 rounds via `services/intake-agent`

OpenAPI documents will live in `packages/contracts/openapi/` when the endpoints are implemented.
