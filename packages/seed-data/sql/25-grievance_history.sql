-- grievance_history: synthetic historical cases for local/dev seeding and later RAG.
-- Columns mirror mock_grievance_history.csv. This table is separate from live
-- Part 1 `grievances` so intake flow tables stay unchanged.
-- embedding stays nullable/unused during Part 1 (Part 2 workers fill it later).
CREATE TABLE IF NOT EXISTS grievance_history (
    grievance_id             VARCHAR(24) PRIMARY KEY,
    complaint_text           TEXT        NOT NULL,
    category_id              VARCHAR(16) NOT NULL REFERENCES category_master(category_id),
    category                 TEXT        NOT NULL,
    subcategory              TEXT        NOT NULL,
    department_id            VARCHAR(16) NOT NULL REFERENCES department_directory(department_id),
    broad_location_taluka    TEXT        REFERENCES talukas(taluka_name),
    broad_location_locality  TEXT,
    submission_date          DATE        NOT NULL,
    resolution_date          DATE,
    status                   TEXT        NOT NULL,
    resolution_text          TEXT,
    citizen_feedback         TEXT,
    priority                 VARCHAR(16) NOT NULL
                                 CHECK (priority IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    sla_days                 SMALLINT    NOT NULL CHECK (sla_days > 0),
    sensitive                BOOLEAN     NOT NULL DEFAULT FALSE,
    identity_hiding          BOOLEAN     NOT NULL DEFAULT FALSE,
    resolution_actor         TEXT,
    ai_auto_closed           BOOLEAN     NOT NULL DEFAULT FALSE,
    data_origin              TEXT        NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    embedding                vector(1536),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_history_category ON grievance_history(category_id);
CREATE INDEX IF NOT EXISTS idx_history_department ON grievance_history(department_id);
CREATE INDEX IF NOT EXISTS idx_history_taluka ON grievance_history(broad_location_taluka);
