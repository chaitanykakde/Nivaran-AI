ALTER TABLE incident_work_orders ADD COLUMN IF NOT EXISTS task_key uuid NOT NULL DEFAULT gen_random_uuid(),
    ADD COLUMN IF NOT EXISTS progress_revision integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS superseded_by uuid REFERENCES incident_work_orders(id),
    ADD COLUMN IF NOT EXISTS transfer_blocked boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS task_owner_events (
    event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    task_key uuid NOT NULL,
    work_order_id uuid NOT NULL REFERENCES incident_work_orders(id),
    from_department text,
    to_department text NOT NULL REFERENCES department_directory(department_id),
    progress_revision integer NOT NULL,
    reason text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_task_ownership ON task_owner_events(task_key,progress_revision);
DROP TRIGGER IF EXISTS task_owner_event_immutable ON task_owner_events;
CREATE TRIGGER task_owner_event_immutable BEFORE UPDATE OR DELETE ON task_owner_events
    FOR EACH ROW EXECUTE FUNCTION policy_registry_immutable();
CREATE OR REPLACE FUNCTION task_progress_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.interim_relief_note IS DISTINCT FROM OLD.interim_relief_note AND length(trim(COALESCE(NEW.interim_relief_note,'')))>0)
       OR (NEW.completion_note IS DISTINCT FROM OLD.completion_note AND length(trim(COALESCE(NEW.completion_note,'')))>0) THEN
        NEW.progress_revision=OLD.progress_revision+1;
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS task_progress_revision ON incident_work_orders;
CREATE TRIGGER task_progress_revision BEFORE UPDATE ON incident_work_orders
    FOR EACH ROW EXECUTE FUNCTION task_progress_revision();
DO $$ DECLARE item record; BEGIN
    FOR item IN SELECT conname FROM pg_constraint WHERE conrelid='incident_work_orders'::regclass
        AND contype='u' AND pg_get_constraintdef(oid)='UNIQUE (incident_id, work_round, department_id)' LOOP
        EXECUTE format('ALTER TABLE incident_work_orders DROP CONSTRAINT %I',item.conname);
    END LOOP;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS one_current_department_task ON incident_work_orders(incident_id,work_round,department_id) WHERE superseded_by IS NULL;
