-- grievances: submitted grievances. Forward-compatible schema -- all Part 1 + Part 2
-- columns exist from day 1; Part 2 columns are NULLable and unused during Part 1.
CREATE TABLE IF NOT EXISTS grievances (
    grievance_id             VARCHAR(24) PRIMARY KEY,         -- GRV-YYYY-NNNNNN
    draft_id                 UUID        REFERENCES intake_drafts(draft_id),
    category_id              VARCHAR(16) NOT NULL REFERENCES category_master(category_id),
    responsible_department_id VARCHAR(16) NOT NULL REFERENCES department_directory(department_id),
    broad_location_taluka    TEXT,
    broad_location_locality  TEXT,
    priority                 VARCHAR(16) NOT NULL DEFAULT 'MEDIUM'
                                 CHECK (priority IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    privacy_mode             VARCHAR(16) NOT NULL DEFAULT 'ANONYMOUS'
                                 CHECK (privacy_mode IN ('ANONYMOUS','MASKED_RELAY','IDENTIFIED')),
    anon_relay_token         TEXT,
    sensitive                BOOLEAN     NOT NULL DEFAULT FALSE,
    identity_hiding          BOOLEAN     NOT NULL DEFAULT FALSE,
    scrubbed_summary         TEXT,
    status                   VARCHAR(24) NOT NULL DEFAULT 'SUBMITTED'
                                 CHECK (status IN (
                                     'SUBMITTED','OPEN','IN_REVIEW','WAITING_ON_DEPT',
                                     'PARTIALLY_RESOLVED','RESOLVED','DISPUTED','REOPENED','CLOSED'
                                 )),
    ext_metadata             JSONB       NOT NULL DEFAULT '{}',
    submitted_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- ---- Part 2 (nullable / unused in Part 1) ------------------------------
    langfuse_trace_url       TEXT,
    embedding                vector(1536),
    assigned_officer         TEXT,
    sla_due_at               TIMESTAMPTZ,
    resolved_at              TIMESTAMPTZ,
    duplicate_cluster_id     TEXT,
    predicted_sla_days       SMALLINT
);

-- Read-only status queries and officer worklists (Part 2).
CREATE INDEX IF NOT EXISTS idx_grievances_status ON grievances(status);
CREATE INDEX IF NOT EXISTS idx_grievances_dept_status ON grievances(responsible_department_id, status);
