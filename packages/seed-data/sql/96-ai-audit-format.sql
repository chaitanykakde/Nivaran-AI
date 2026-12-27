-- Normalize future AI audit events at the write boundary. Historical records stay append-only.
CREATE OR REPLACE FUNCTION audit_logs_capture_ai_record()
RETURNS trigger AS $$
DECLARE
    recorded_confidence jsonb;
    audit_record jsonb;
    case_draft uuid;
BEGIN
    IF NEW.actor <> 'AI_SYSTEM' OR COALESCE(NEW.actor_type, 'AI_SYSTEM') <> 'AI_SYSTEM' THEN
        RETURN NEW;
    END IF;

    recorded_confidence := COALESCE(NULLIF(NEW.metadata->'confidence', 'null'::jsonb),
                                    NEW.model_meta->'confidence');
    IF jsonb_typeof(recorded_confidence) = 'number' THEN
        IF (recorded_confidence #>> '{}')::numeric NOT BETWEEN 0 AND 1 THEN
            recorded_confidence := NULL;
        END IF;
    ELSE
        recorded_confidence := NULL;
    END IF;

    audit_record := jsonb_build_object(
        'actor', 'AI_SYSTEM',
        'model', COALESCE(NULLIF(NEW.metadata->>'model', ''), NULLIF(NEW.model_meta->>'model', ''),
                          NULLIF(NEW.metadata->>'llm_used', ''),
                          CASE NEW.action
                              WHEN 'comp3.routed' THEN 'rules-based-router'
                              WHEN 'resolution.demo_directory_verified' THEN 'synthetic-directory-executor'
                          END),
        'confidence', recorded_confidence,
        'timestamp', to_char(NEW.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'reasoning', CASE
            WHEN NEW.action = 'resolution.demo_directory_verified' THEN
                'The authorized synthetic directory correction was written and verified by read-back.'
            WHEN NEW.action = 'comp3.routed' THEN
                concat('The rules router selected ', COALESCE(NEW.metadata->>'lane', 'a handling lane'),
                       ' under policy ', COALESCE(NEW.reason_code, 'UNSPECIFIED'), '.')
            WHEN NEW.action = 'comp2.enriched' THEN
                concat('Historical retrieval and incident grouping completed; policy result: ',
                       COALESCE(NEW.reason_code, 'UNSPECIFIED'), '.')
            WHEN NEW.reason_code IS NOT NULL THEN concat('Recorded decision code: ', NEW.reason_code, '.')
            ELSE concat('Recorded workflow event: ', NEW.action, '.')
        END
    );
    NEW.metadata := jsonb_set(NEW.metadata, '{ai_audit}', audit_record);
    IF NEW.draft_id IS NULL AND NEW.grievance_id IS NOT NULL THEN
        SELECT draft_id INTO case_draft FROM grievances WHERE grievance_id = NEW.grievance_id;
    END IF;
    IF COALESCE(NEW.draft_id::text, case_draft::text, NEW.grievance_id) IS NOT NULL THEN
        INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
        VALUES (concat('ai-audit:', NEW.id), 'AI_AUDIT_TRACE', 'AI_AUDIT', NEW.id::text,
                jsonb_build_object(
                    'action', NEW.action,
                    'trace_ref', COALESCE(NEW.draft_id::text, case_draft::text, NEW.grievance_id),
                    'audit', audit_record
                ))
        ON CONFLICT (idempotency_key) DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_logs_capture_ai_record ON audit_logs;
CREATE TRIGGER trg_audit_logs_capture_ai_record
    BEFORE INSERT ON audit_logs FOR EACH ROW EXECUTE FUNCTION audit_logs_capture_ai_record();
