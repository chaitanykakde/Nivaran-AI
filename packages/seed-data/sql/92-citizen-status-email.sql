-- Capture all status transitions regardless of whether an officer, API or worker writes.
-- Store only an opaque case reference/status. Resolve account email at dispatch time.
CREATE OR REPLACE FUNCTION queue_citizen_status_email() RETURNS trigger AS $$
BEGIN
    IF NEW.citizen_id IS NULL OR NEW.privacy_mode <> 'IDENTIFIED'
       OR NEW.identity_hiding OR NEW.sensitive OR NEW.is_historical THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF NEW.status IS NOT DISTINCT FROM OLD.status THEN RETURN NEW; END IF;
    END IF;
    INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload)
    VALUES('citizen-email:' || gen_random_uuid()::text,'CITIZEN_EMAIL','GRIEVANCE',NEW.grievance_id,
           jsonb_build_object('grievance_id',NEW.grievance_id,'status',NEW.status));
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS citizen_status_email ON grievances;
CREATE TRIGGER citizen_status_email AFTER INSERT OR UPDATE OF status ON grievances
FOR EACH ROW EXECUTE FUNCTION queue_citizen_status_email();
