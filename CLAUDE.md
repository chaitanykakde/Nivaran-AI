# CLAUDE.md — Nivaran AI working rules

Guidance for AI agents (Claude Code) working in this repository. Read before each task.

## Standing rules

1. **Progress tracking in `vishal-docs/` (MANDATORY, never forget).**
   - `vishal-docs/` is gitignored and must NEVER be committed.
   - For **every stage/feature implemented**, write a **~10-line summary** file in `vishal-docs/`
     (e.g. `vishal-docs/stage-1-contracts.md`), describing what was built, where, and why.
   - This log lets the human owner (Vishal) verify work matches intent. Keep it current:
     add one summary per stage as you go, and backfill any stage that is missing one.

2. **Branch naming.** The collaborator working branch is named **`backend`**.
   Only create or switch branches when the user explicitly asks — never pre-emptively.

3. **Scope / status.** Reference spec: *Nivaran AI Part 1 System Design & Schemas*.
   Implemented: Components 1–3 (contracts, schema, adapter, intake API, LangGraph agent),
   Component 4 Part 2 SQS workers (`services/workers`), officer/admin RBAC skeleton,
   env-gated Langfuse hook, real boto3 SQS publisher.
   Officer live push is SSE at `/api/officer/events`. Still deferred: S3 pre-signed upload, full department-email JWT RBAC.
   Embeddings are Gemini (`gemini-embedding-001-v1`) in production, mock in tests. Citizen browser intake is the React website in `apps/web` (CloudFront `/`). Native Flutter applications remain in their existing app folders; officer and admin browser workflows use the React console in `apps/admin`.

4. **Privacy & security invariants.**
   - Never store raw Web/App audio. Clients send transcript + metadata only.
   - `stream_token` / `receipt_token` stored ONLY as SHA-256 hashes (`CHAR(64)`).
   - Deterministic PII scrub (`[PHONE]` / `[ID_REF]` / `[ADDR_REF]`) before any
     LLM / embedding / trace step.
   - `category_master.sensitive = true` OR `identity_hiding = true` forces
     `MASKED_RELAY` + `ANON-xxx`, overriding login state.

5. **Reproducibility.** Python `>=3.11,<3.13`, Terraform `>=1.6,<2.0`. Config is env-driven
   (`.env.example`); no hardcoded AWS profiles/account IDs/secrets. Tests run offline & deterministic.

## Canonical enum values (do not drift)

- `Channel`: `WEB | APP | WHATSAPP | EMAIL | TELEGRAM | MCP | VOICE` (supplied by the transport, never asked of the citizen)
- `DraftStatus`: `DRAFT | NEEDS_INFO | AWAITING_CONFIRM | SUBMITTED | EXPIRED`
- `GrievanceStatus`: `SUBMITTED | IN_REVIEW | RESOLVED | DISPUTED | CLOSED`
- `PrivacyMode`: `ANONYMOUS | MASKED_RELAY | IDENTIFIED`
- `Urgency`: `LOW | MEDIUM | HIGH | CRITICAL`
- Codes: categories `C001..C030`, departments `D001..D020` (`D020` = routing fallback)
- `grievance_id` format: `GRV-YYYY-NNNNNN` (displayed as `#GRV`)
