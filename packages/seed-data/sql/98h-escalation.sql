-- Explicit synthetic ownership labels. These mappings never grant login authority.
CREATE TABLE IF NOT EXISTS escalation_owners (
    department_id text NOT NULL REFERENCES department_directory(department_id),
    level text NOT NULL CHECK (level IN ('DUTY','SUPERVISOR','SENIOR')),
    owner_key text NOT NULL UNIQUE,
    display_name text NOT NULL,
    PRIMARY KEY(department_id,level)
);
CREATE TABLE IF NOT EXISTS case_escalations (
    grievance_id varchar(24) PRIMARY KEY REFERENCES grievances(grievance_id),
    department_id text NOT NULL REFERENCES department_directory(department_id),
    level text NOT NULL CHECK (level IN ('DUTY','SUPERVISOR','SENIOR')),
    owner_key text NOT NULL REFERENCES escalation_owners(owner_key),
    level_started_at timestamptz NOT NULL,
    level_due_at timestamptz NOT NULL,
    service_due_at timestamptz NOT NULL,
    supervisor_hours integer NOT NULL CHECK (supervisor_hours>0),
    senior_hours integer NOT NULL CHECK (senior_hours>0),
    policy_version text NOT NULL REFERENCES policy_versions(version),
    revision integer NOT NULL DEFAULT 1 CHECK (revision>0),
    intervention_required boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_escalation_due ON case_escalations(level_due_at) WHERE NOT intervention_required;
CREATE TABLE IF NOT EXISTS escalation_events (
    event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_order bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    grievance_id varchar(24) NOT NULL REFERENCES grievances(grievance_id),
    trigger_key text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('DUTY_ASSIGNED','ADVANCED','INTERVENTION_REQUIRED','RECONCILED','POLICY_UPDATED')),
    reason text NOT NULL,
    from_level text,
    to_level text NOT NULL CHECK (to_level IN ('DUTY','SUPERVISOR','SENIOR')),
    owner_key text NOT NULL REFERENCES escalation_owners(owner_key),
    department_id text NOT NULL REFERENCES department_directory(department_id),
    level_started_at timestamptz NOT NULL,
    level_due_at timestamptz NOT NULL,
    service_due_at timestamptz NOT NULL,
    policy_version text NOT NULL REFERENCES policy_versions(version),
    occurred_at timestamptz NOT NULL,
    UNIQUE(grievance_id,trigger_key)
);
ALTER TABLE escalation_events ADD COLUMN IF NOT EXISTS event_order bigint GENERATED ALWAYS AS IDENTITY;
DROP TRIGGER IF EXISTS escalation_event_immutable ON escalation_events;
CREATE TRIGGER escalation_event_immutable BEFORE UPDATE OR DELETE ON escalation_events
    FOR EACH ROW EXECUTE FUNCTION policy_registry_immutable();
CREATE TABLE IF NOT EXISTS escalation_notifications (
    notification_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id uuid NOT NULL REFERENCES escalation_events(event_id),
    audience text NOT NULL CHECK (audience IN ('OFFICER','CITIZEN')),
    grievance_id varchar(24) NOT NULL REFERENCES grievances(grievance_id),
    department_id text NOT NULL REFERENCES department_directory(department_id),
    owner_key text NOT NULL REFERENCES escalation_owners(owner_key),
    level text NOT NULL CHECK (level IN ('DUTY','SUPERVISOR','SENIOR')),
    kind text NOT NULL,
    level_due_at timestamptz NOT NULL,
    delivered_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(event_id,audience)
);
CREATE INDEX IF NOT EXISTS idx_escalation_inbox ON escalation_notifications(audience,department_id,delivered_at DESC);
