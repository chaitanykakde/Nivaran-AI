-- Extend audit_logs for Component 2/3 actor types and make the table append-only.
-- Drop the trigger first so this migration stays idempotent.

DROP TRIGGER IF EXISTS trg_audit_logs_no_update ON audit_logs;

ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS actor_type TEXT;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS actor_id TEXT;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS incident_id UUID;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS reason_code TEXT;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS trace_id TEXT;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

UPDATE audit_logs
SET actor_type = CASE
        WHEN actor IN ('AI_SYSTEM', 'HUMAN_OFFICER', 'SYSTEM_WORKER') THEN actor
        ELSE 'AI_SYSTEM'
    END,
    actor_id = COALESCE(actor_id, actor, 'AI_SYSTEM')
WHERE actor_type IS NULL;

ALTER TABLE audit_logs DROP CONSTRAINT IF EXISTS audit_logs_actor_type_check;
ALTER TABLE audit_logs ADD CONSTRAINT audit_logs_actor_type_check CHECK (
    actor_type IS NULL OR actor_type IN ('AI_SYSTEM', 'HUMAN_OFFICER', 'SYSTEM_WORKER')
);

CREATE OR REPLACE FUNCTION audit_logs_forbid_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_logs_no_update
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit_logs_forbid_mutation();
