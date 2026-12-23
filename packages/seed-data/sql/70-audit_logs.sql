-- audit_logs: AI_SYSTEM audit trail. Only scrubbed (PII-redacted) input is ever stored.
CREATE TABLE IF NOT EXISTS audit_logs (
    id             BIGSERIAL   PRIMARY KEY,
    actor          TEXT        NOT NULL DEFAULT 'AI_SYSTEM',
    action         TEXT        NOT NULL,
    draft_id       UUID,
    grievance_id   VARCHAR(24),
    scrubbed_input TEXT,                                     -- post-scrub text only; never raw PII
    model_meta     JSONB       NOT NULL DEFAULT '{}',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Trace all audit events for a given grievance.
CREATE INDEX IF NOT EXISTS idx_audit_grievance ON audit_logs(grievance_id);
