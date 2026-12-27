ALTER TABLE incidents
    ADD COLUMN IF NOT EXISTS routing_lane text CHECK (routing_lane IN ('HUMAN_QUEUE','AI_LANE')),
    ADD COLUMN IF NOT EXISTS transfer_count integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS parent_incident_id uuid REFERENCES incidents(incident_id),
    ADD COLUMN IF NOT EXISTS ai_taken_over_at timestamptz,
    ADD COLUMN IF NOT EXISTS ai_taken_over_by text,
    ADD COLUMN IF NOT EXISTS work_round integer NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS provisional boolean NOT NULL DEFAULT false;
ALTER TABLE incidents DROP CONSTRAINT IF EXISTS incidents_status_check;
ALTER TABLE incidents ADD CONSTRAINT incidents_status_check CHECK (status IN (
    'OPEN','IN_REVIEW','PARTIALLY_RESOLVED','RESOLVED','REOPENED',
    'WAITING_ON_DEPT','WORK_COMPLETED','RESOLVED_PENDING_ACK','CLOSED','READY_FOR_CENTRAL_APPROVAL'
));
ALTER TABLE grievances
    ADD COLUMN IF NOT EXISTS dispute_reason text,
    ADD COLUMN IF NOT EXISTS disputed_at timestamptz;

CREATE TABLE IF NOT EXISTS joint_work_orders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id uuid NOT NULL UNIQUE REFERENCES incidents(incident_id),
    umbrella_dept_id text NOT NULL DEFAULT 'D020' REFERENCES department_directory(department_id),
    status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','COMPLETED','SUPERSEDED')),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident_work_orders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id uuid NOT NULL REFERENCES incidents(incident_id),
    joint_work_order_id uuid REFERENCES joint_work_orders(id),
    work_round integer NOT NULL,
    department_id text NOT NULL REFERENCES department_directory(department_id),
    taluka_id text,
    status text NOT NULL DEFAULT 'ASSIGNED' CHECK (status IN (
        'ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','WORK_COMPLETED','RETURNED','WAIVED'
    )),
    instructions text NOT NULL,
    assigned_crew_note text,
    interim_relief_note text,
    completion_note text,
    is_redacted boolean NOT NULL DEFAULT false,
    proof_required boolean NOT NULL DEFAULT true,
    waive_reason text,
    due_at timestamptz NOT NULL,
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (incident_id, work_round, department_id)
);
CREATE INDEX IF NOT EXISTS idx_incident_order_department ON incident_work_orders (department_id, due_at);
ALTER TABLE grievance_attachments
    ADD COLUMN IF NOT EXISTS incident_id uuid REFERENCES incidents(incident_id),
    ADD COLUMN IF NOT EXISTS work_order_id uuid REFERENCES incident_work_orders(id);

CREATE TABLE IF NOT EXISTS incident_messages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id uuid NOT NULL REFERENCES incidents(incident_id),
    grievance_id varchar(24) NOT NULL REFERENCES grievances(grievance_id),
    work_order_id uuid REFERENCES incident_work_orders(id),
    sender_role text NOT NULL CHECK (sender_role IN ('HUMAN_OFFICER','CITIZEN')),
    relay_alias text,
    body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_incident_messages_thread ON incident_messages (incident_id, grievance_id, created_at);

CREATE OR REPLACE FUNCTION incident_desk_allocate(member grievances, parent uuid DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE result uuid;
BEGIN
    INSERT INTO incidents (
        incident_code, status, category_id, department_id, taluka_id, member_count,
        is_private_isolated, sla_deadline, routing_lane, parent_incident_id, provisional
    ) VALUES (
        'INC-' || to_char(now(), 'YYYY') || '-D' || nextval('incident_code_seq'),
        CASE WHEN parent IS NOT NULL THEN 'REOPENED'
             WHEN member.status IN ('RESOLVED','CLOSED','RESOLVED_PENDING_ACK') THEN member.status
             ELSE 'OPEN' END,
        member.category_id, member.responsible_department_id, COALESCE(member.taluka_id, 'UNMAPPED'), 1,
        member.sensitive OR member.identity_hiding,
        COALESCE(member.sla_due_at, now() + make_interval(days => (
            SELECT sla_days FROM category_master WHERE category_id=member.category_id
        ))),
        CASE WHEN parent IS NOT NULL OR member.sensitive OR member.identity_hiding
             THEN 'HUMAN_QUEUE' ELSE member.routing_lane END, parent,
        parent IS NULL AND member.status='SUBMITTED'
    ) RETURNING incident_id INTO result;
    RETURN result;
END $$;

UPDATE grievances g SET incident_id=incident_desk_allocate(g)
WHERE incident_id IS NULL;
UPDATE incidents i SET routing_lane = x.lane
FROM (
    SELECT incident_id, CASE
        WHEN bool_or(sensitive OR identity_hiding OR needs_location_triage OR routing_lane='HUMAN_QUEUE'
                     OR status IN ('DISPUTED','REOPENED')) THEN 'HUMAN_QUEUE'
        WHEN bool_and(routing_lane IS NOT DISTINCT FROM 'AI_LANE') THEN 'AI_LANE'
        ELSE NULL END AS lane
    FROM grievances GROUP BY incident_id
) x WHERE x.incident_id=i.incident_id AND i.routing_lane IS NULL;

CREATE OR REPLACE FUNCTION incident_desk_attach_member()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.incident_id IS NULL THEN
        NEW.incident_id := incident_desk_allocate(NEW);
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_incident_desk_attach_member ON grievances;
CREATE TRIGGER trg_incident_desk_attach_member
BEFORE INSERT ON grievances FOR EACH ROW EXECUTE FUNCTION incident_desk_attach_member();

CREATE OR REPLACE FUNCTION incident_desk_completion_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IN ('RESOLVED_PENDING_ACK','RESOLVED','CLOSED')
       AND NEW.status IS DISTINCT FROM OLD.status
       AND EXISTS (SELECT 1 FROM joint_work_orders WHERE incident_id=NEW.incident_id AND status='ACTIVE')
       AND (
           NOT EXISTS (SELECT 1 FROM incident_work_orders WHERE incident_id=NEW.incident_id AND work_round=NEW.work_round)
           OR EXISTS (SELECT 1 FROM incident_work_orders WHERE incident_id=NEW.incident_id
                      AND work_round=NEW.work_round AND status NOT IN ('WORK_COMPLETED','WAIVED'))
       ) THEN
        RAISE EXCEPTION 'Joint incident has unfinished department work orders' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_incident_desk_completion_guard ON incidents;
CREATE TRIGGER trg_incident_desk_completion_guard
BEFORE UPDATE OF status ON incidents FOR EACH ROW EXECUTE FUNCTION incident_desk_completion_guard();
