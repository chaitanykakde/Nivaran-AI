ALTER TABLE grievance_attachments
    ADD COLUMN IF NOT EXISTS intake_image_summary jsonb,
    ADD COLUMN IF NOT EXISTS image_summary_status text CHECK (image_summary_status IN ('ASSESSED','INCONCLUSIVE','UNAVAILABLE')),
    ADD COLUMN IF NOT EXISTS image_summary_model text,
    ADD COLUMN IF NOT EXISTS image_summary_version integer,
    ADD COLUMN IF NOT EXISTS image_sha256 text,
    ADD COLUMN IF NOT EXISTS normalized_pixel_sha256 text;
CREATE INDEX IF NOT EXISTS idx_attachment_order_kind ON grievance_attachments(work_order_id,kind);
ALTER TABLE incidents
    ADD COLUMN IF NOT EXISTS workflow_version integer NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS recurrence_count integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS is_chronic_hotspot boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS enrichment_snapshot jsonb NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS enriched_at timestamptz;
ALTER TABLE incidents DROP CONSTRAINT IF EXISTS incidents_status_check;
ALTER TABLE incidents ADD CONSTRAINT incidents_status_check CHECK (status IN (
    'OPEN','IN_REVIEW','PARTIALLY_RESOLVED','RESOLVED','REOPENED','WAITING_ON_DEPT',
    'WORK_COMPLETED','RESOLVED_PENDING_ACK','CLOSED','READY_FOR_CENTRAL_APPROVAL'));
-- The earlier migration is reapplied by the repository migration runner.
ALTER TABLE incident_work_orders DROP CONSTRAINT IF EXISTS incident_work_orders_status_check;
ALTER TABLE incident_work_orders ADD CONSTRAINT incident_work_orders_status_check CHECK (status IN (
    'ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','WORK_COMPLETED','RETURNED','WAIVED',
    'PENDING_VERIFICATION','VERIFIED_PASS','REVISION_REQUESTED'));
ALTER TABLE incident_work_orders
    ADD COLUMN IF NOT EXISTS submission_version integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS verification_attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS verified_at timestamptz,
    ADD COLUMN IF NOT EXISTS human_verification_disposition text;
CREATE TABLE IF NOT EXISTS incident_agent_memory (
    incident_id uuid REFERENCES incidents NOT NULL,
    work_round integer NOT NULL,
    brief_version integer NOT NULL,
    verification_brief jsonb,
    planner_result jsonb,
    model text,
    policy_version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(incident_id,work_round,brief_version)
);
CREATE TABLE IF NOT EXISTS work_order_submissions (
    work_order_id uuid REFERENCES incident_work_orders NOT NULL,
    submission_version integer NOT NULL,
    work_round integer NOT NULL,
    workflow_version integer NOT NULL,
    brief_version integer NOT NULL,
    submission_key text,
    completion_note text NOT NULL,
    evidence jsonb NOT NULL,
    judge_verdict jsonb,
    reason_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(work_order_id,submission_version),
    UNIQUE(work_order_id,submission_key)
);
CREATE TABLE IF NOT EXISTS work_order_dependencies (
    predecessor_id uuid REFERENCES incident_work_orders NOT NULL,
    successor_id uuid REFERENCES incident_work_orders NOT NULL,
    CHECK(predecessor_id<>successor_id),
    PRIMARY KEY(predecessor_id,successor_id)
);
CREATE INDEX IF NOT EXISTS idx_order_successor ON work_order_dependencies(successor_id);
CREATE TABLE IF NOT EXISTS sla_alert_log (
    work_order_id uuid REFERENCES incident_work_orders NOT NULL,
    deadline_version timestamptz NOT NULL,
    tier text NOT NULL,
    audience_key text NOT NULL,
    rule text NOT NULL,
    elapsed_fraction double precision NOT NULL,
    remaining_seconds double precision NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(work_order_id,deadline_version,tier,audience_key)
);
ALTER TABLE outbox_events ADD COLUMN IF NOT EXISTS claim_until timestamptz,
    ADD COLUMN IF NOT EXISTS claim_token uuid;
CREATE INDEX IF NOT EXISTS idx_agent_outbox_claim ON outbox_events(event_type,next_attempt_at) WHERE status='PENDING';
CREATE INDEX IF NOT EXISTS idx_resolved_incident_recurrence ON incidents(category_id,taluka_id,resolved_at)
    WHERE status IN ('RESOLVED','CLOSED') AND NOT is_private_isolated;

CREATE OR REPLACE FUNCTION incident_desk_completion_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IN ('RESOLVED_PENDING_ACK','RESOLVED','CLOSED')
       AND NEW.status IS DISTINCT FROM OLD.status
       AND EXISTS (SELECT 1 FROM incident_work_orders w WHERE w.incident_id=NEW.incident_id
           AND w.work_round=NEW.work_round
           AND w.status<>'RETURNED'
           AND NOT (w.status='VERIFIED_PASS' OR (w.status='WAIVED' AND w.waive_reason IS NOT NULL)
                    OR (w.status='WORK_COMPLETED' AND w.human_verification_disposition IS NOT NULL))) THEN
        RAISE EXCEPTION 'Incident has unverified work orders' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
