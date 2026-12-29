CREATE TABLE IF NOT EXISTS officer_notifications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    work_order_id uuid NOT NULL REFERENCES incident_work_orders(id),
    kind text NOT NULL CHECK (kind IN ('ASSIGNED','SLA_REMINDER','REVISION_REQUESTED')),
    created_at timestamptz NOT NULL DEFAULT now(),
    dedup_key text NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_officer_notifications_order ON officer_notifications(work_order_id, created_at DESC);
CREATE TABLE IF NOT EXISTS officer_notification_reads (
    notification_id uuid REFERENCES officer_notifications(id) ON DELETE CASCADE,
    username text NOT NULL,
    PRIMARY KEY (notification_id, username)
);
CREATE OR REPLACE FUNCTION notify_officer_work_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO officer_notifications(work_order_id,kind,dedup_key)
        VALUES (NEW.id,'ASSIGNED','assigned:' || NEW.id) ON CONFLICT DO NOTHING;
    ELSIF NEW.status = 'REVISION_REQUESTED' AND OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO officer_notifications(work_order_id,kind,dedup_key)
        VALUES (NEW.id,'REVISION_REQUESTED','revision:' || NEW.id || ':' || NEW.submission_version)
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_notify_officer_work_order ON incident_work_orders;
CREATE TRIGGER trg_notify_officer_work_order AFTER INSERT OR UPDATE OF status ON incident_work_orders
    FOR EACH ROW EXECUTE FUNCTION notify_officer_work_order();
