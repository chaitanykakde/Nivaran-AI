-- category_master: grievance taxonomy (C001..C030).
-- Mirrors csv/grievance_category_master.csv.
-- sensitive OR identity_hiding -> intake must force MASKED_RELAY + ANON-xxx (enforced in app layer).
CREATE TABLE IF NOT EXISTS category_master (
    category_id              VARCHAR(16)  PRIMARY KEY,       -- C001..C030
    category                 TEXT         NOT NULL,
    subcategory              TEXT         NOT NULL,
    responsible_department_id VARCHAR(16) NOT NULL REFERENCES department_directory(department_id),
    responsible_department   TEXT         NOT NULL,
    default_assignee         TEXT         NOT NULL,
    sla_days                 SMALLINT     NOT NULL CHECK (sla_days > 0),
    sensitive                BOOLEAN      NOT NULL DEFAULT FALSE,
    identity_hiding          BOOLEAN      NOT NULL DEFAULT FALSE,
    default_priority         VARCHAR(16)  NOT NULL CHECK (default_priority IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    auto_resolution_allowed  BOOLEAN      NOT NULL DEFAULT TRUE,
    policy_note              TEXT,
    updated_at               TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Routing lookups filter by owning department.
CREATE INDEX IF NOT EXISTS idx_cat_dept ON category_master(responsible_department_id);
