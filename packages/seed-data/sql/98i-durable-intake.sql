-- One committed submission per draft, recoverable only with its private capability.
-- No raw capability or receipt is stored on the server.
CREATE TABLE IF NOT EXISTS submission_operations (
    draft_id uuid PRIMARY KEY REFERENCES intake_drafts(draft_id),
    recovery_hash char(64) NOT NULL UNIQUE,
    grievance_id varchar(24) NOT NULL UNIQUE REFERENCES grievances(grievance_id),
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS citizen_activity_at timestamptz NOT NULL DEFAULT now();
CREATE OR REPLACE FUNCTION draft_citizen_activity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.scrubbed_text IS DISTINCT FROM OLD.scrubbed_text
       OR NEW.address IS DISTINCT FROM OLD.address
       OR NEW.nearby_landmark IS DISTINCT FROM OLD.nearby_landmark
       OR NEW.ext_metadata->'policy_answers' IS DISTINCT FROM OLD.ext_metadata->'policy_answers'
       OR NEW.ext_metadata->'images_skipped' IS DISTINCT FROM OLD.ext_metadata->'images_skipped'
       OR (NEW.status='AWAITING_CONFIRM' AND OLD.status<>'AWAITING_CONFIRM') THEN
        NEW.citizen_activity_at=now();
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS draft_citizen_activity ON intake_drafts;
CREATE TRIGGER draft_citizen_activity BEFORE UPDATE ON intake_drafts
    FOR EACH ROW EXECUTE FUNCTION draft_citizen_activity();
CREATE TABLE IF NOT EXISTS draft_reminders (
    reminder_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    draft_id uuid NOT NULL REFERENCES intake_drafts(draft_id),
    stage text NOT NULL CHECK(stage IN ('NEEDS_INFO','AWAITING_CONFIRM')),
    activity_at timestamptz NOT NULL,
    needs_officer_attention boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    delivered_at timestamptz,
    UNIQUE(draft_id,stage,activity_at)
);
