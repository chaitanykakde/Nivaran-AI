ALTER TABLE policy_active ADD COLUMN IF NOT EXISTS runtime_enabled boolean NOT NULL DEFAULT false;
ALTER TABLE policy_application_jobs ADD COLUMN IF NOT EXISTS processed_count integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS completed_at timestamptz,
    ADD COLUMN IF NOT EXISTS outcome text;
ALTER TABLE category_master ADD COLUMN IF NOT EXISTS policy_version text,
    ADD COLUMN IF NOT EXISTS required_fields text[] NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS evidence_mode text NOT NULL DEFAULT 'original',
    ADD COLUMN IF NOT EXISTS escalation_hours integer[] NOT NULL DEFAULT '{24,12}';

CREATE TABLE IF NOT EXISTS policy_case_decisions (
    grievance_id varchar(24) NOT NULL REFERENCES grievances(grievance_id),
    version text NOT NULL REFERENCES policy_versions(version),
    previous_department text,
    previous_deadline timestamptz,
    decision jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(grievance_id,version)
);
DROP TRIGGER IF EXISTS policy_case_decision_immutable ON policy_case_decisions;
CREATE TRIGGER policy_case_decision_immutable BEFORE UPDATE OR DELETE ON policy_case_decisions
    FOR EACH ROW EXECUTE FUNCTION policy_registry_immutable();

CREATE OR REPLACE FUNCTION policy_runtime_completion_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE active text;
BEGIN
    SELECT version INTO active FROM policy_active WHERE singleton AND runtime_enabled;
    IF active IS NULL OR NEW.is_historical THEN RETURN NEW; END IF;
    IF TG_OP='UPDATE' AND (
        (NEW.ext_metadata IS DISTINCT FROM OLD.ext_metadata AND NEW.ext_metadata->>'policy_version' IS DISTINCT FROM active)
        OR (OLD.sensitive AND NOT NEW.sensitive) OR (OLD.identity_hiding AND NOT NEW.identity_hiding)
    ) THEN
        RAISE EXCEPTION 'Stale policy or privacy downgrade' USING ERRCODE='40001';
    END IF;
    IF TG_OP='INSERT' OR (NEW.status IS DISTINCT FROM OLD.status AND
                         NEW.status IN ('RESOLVED','CLOSED','RESOLVED_PENDING_ACK')) THEN
        IF NEW.ext_metadata->>'policy_version' IS DISTINCT FROM active THEN
            RAISE EXCEPTION 'Case policy changed; refresh before applying this action' USING ERRCODE='40001';
        END IF;
        IF NEW.resolution_actor='AI_SYSTEM' AND NEW.status IN ('RESOLVED','CLOSED','RESOLVED_PENDING_ACK') AND
           (NEW.human_review OR NEW.sensitive OR NEW.identity_hiding OR
            COALESCE((NEW.ext_metadata->'policy_decision'->>'requires_review')::boolean,true) OR
            NOT COALESCE((NEW.ext_metadata->'policy_decision'->>'answers_complete')::boolean,false)) THEN
            RAISE EXCEPTION 'Active policy requires human review or missing information' USING ERRCODE='42501';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS policy_runtime_completion_guard ON grievances;
CREATE TRIGGER policy_runtime_completion_guard BEFORE INSERT OR UPDATE ON grievances
    FOR EACH ROW EXECUTE FUNCTION policy_runtime_completion_guard();
