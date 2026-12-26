-- Citizen email is for resolution milestones. Work-order activity stays in the portal.
CREATE OR REPLACE FUNCTION queue_citizen_status_email() RETURNS trigger AS $$
BEGIN
    IF NEW.status NOT IN ('RESOLVED_PENDING_ACK', 'CLOSED')
       OR NEW.citizen_id IS NULL OR NEW.privacy_mode <> 'IDENTIFIED'
       OR NEW.identity_hiding OR NEW.sensitive OR NEW.is_historical THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF NEW.status IS NOT DISTINCT FROM OLD.status THEN RETURN NEW; END IF;
    END IF;
    INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload,next_attempt_at)
    VALUES('citizen-email:' || gen_random_uuid()::text,'CITIZEN_EMAIL','GRIEVANCE',NEW.grievance_id,
           jsonb_build_object('grievance_id',NEW.grievance_id,'status',NEW.status),
           NOW() + INTERVAL '2 minutes');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
