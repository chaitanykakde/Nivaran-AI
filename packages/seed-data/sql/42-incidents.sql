-- Root #INC cluster. Every live #GRV creates or joins one incident.
CREATE TABLE IF NOT EXISTS incidents (
    incident_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_code       TEXT NOT NULL UNIQUE,
    status              TEXT NOT NULL CHECK (status IN (
                            'OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED',
                            'RESOLVED', 'REOPENED'
                        )),
    category_id         TEXT NOT NULL REFERENCES category_master(category_id),
    department_id       TEXT NOT NULL REFERENCES department_directory(department_id),
    taluka_id           TEXT NOT NULL,
    is_private_isolated BOOLEAN NOT NULL DEFAULT FALSE,
    joint_work_order    BOOLEAN NOT NULL DEFAULT FALSE,
    severity            SMALLINT NOT NULL DEFAULT 2 CHECK (severity BETWEEN 1 AND 5),
    member_count        INT NOT NULL DEFAULT 1 CHECK (member_count >= 0),
    centroid_embedding  vector(1536),
    prior_incident_id   UUID REFERENCES incidents(incident_id),
    sla_deadline        TIMESTAMPTZ NOT NULL,
    resolved_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS incident_links (
    link_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    src_incident_id  UUID NOT NULL REFERENCES incidents(incident_id),
    dst_incident_id  UUID NOT NULL REFERENCES incidents(incident_id),
    link_type        TEXT NOT NULL CHECK (link_type IN (
                         'CANDIDATE_RELATED', 'NEAR_CLOSE_OVERLAP',
                         'POST_CLOSURE_SPIKE', 'JOINT_WORK_ORDER'
                     )),
    confidence_score NUMERIC(5,4),
    reason_code      TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (src_incident_id, dst_incident_id, link_type)
);

CREATE SEQUENCE IF NOT EXISTS incident_code_seq;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'grievances_incident_id_fkey'
    ) THEN
        ALTER TABLE grievances
            ADD CONSTRAINT grievances_incident_id_fkey
            FOREIGN KEY (incident_id) REFERENCES incidents(incident_id);
    END IF;
END $$;
