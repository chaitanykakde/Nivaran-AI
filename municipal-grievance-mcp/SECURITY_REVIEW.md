# Security review

## Controls implemented
- Root and MCP Docker build contexts explicitly exclude nested runtime .env files and release archives.
- No backend/admin credentials in frontend code; Brevo key stored as encrypted AWS runtime configuration.
- Official SDK OAuth authorization code + PKCE, exact registered redirects, client-bound single-use codes, rotating refresh, resource-scoped access, revocation and encrypted delegation records.
- OAuth consent signs into existing citizen backend; no model-supplied citizen ID is trusted. Existing session invalidation is checked through /me.
- Explicit citizen confirmation defaults false. A signed short-lived review ticket binds actor, draft and capability hash. Backend performs final validation/transactional commit.
- Catalog IDs fetched from live backend. Missing ward API explicitly reported, no invented jurisdiction data.
- Owner membership checked before MCP status. Anonymous/service credentials cannot query private case status.
- Shared per-actor tool rate limits and per-IP OAuth ingress throttling; body limits; backend timeout handling; no automatic registration retries.
- HTTPS public ingress, CloudFront-only origin port, Host allowlist, non-root/read-only MCP container, dedicated persistent OAuth Redis.
- Login form CSRF cookie + one-time nonce, restrictive CSP, frame denial, no-referrer, no-store. Password and token values are not logged.
- Emails resolve recipients from current database account links and require verified email. Anonymous, sensitive and identity-hiding cases are excluded. Email includes only reference/status/link, no complaint description, identity, photos or receipt capability.
- Durable status-change outbox event from every DB writer, retry/backoff, stable provider idempotency key, mark SENT only after actual provider acknowledgement.

## Limits and remaining review
A model tool boolean cannot independently prove a human clicked a confirmation button. Clients must collect visible user consent; a future trusted UI approval artifact can strengthen this. The backend has no draft-read route, durable one-time receipt replay API, ward directory or read-only anonymous receipt verification endpoint. Do not add bypasses.

OAuth token refresh cannot extend the backend citizen session; reconnect on expiry. Redis now holds encrypted delegated credentials, so protect its volume and encryption secret. No public Redis port is exposed. The staging service credential is not a citizen identity and should be disabled or rotated for public rollout. Existing public grievance status outside MCP still permits lookup by GRV; hardening that API requires an explicit compatibility migration. Existing demo officer passwords and single-host availability remain production-hardening gaps.

Brevo acknowledgement is acceptance, not proof of inbox delivery. At-least-once outbox delivery can duplicate after provider deduplication expires if the process crashes after acceptance and before DB commit. Reconcile provider events rather than asserting exactly-once email. Daily quota exhaustion remains retryable and visible in outbox failures.

Deployment diagnostics encountered a database driver error that included a connection URL. Do not copy it into documentation. Rotate the affected DB credential and restrict access to SSM command diagnostics after rollout. The user-supplied Brevo key was also shared in chat; rotate it through encrypted runtime configuration before broad public use.
