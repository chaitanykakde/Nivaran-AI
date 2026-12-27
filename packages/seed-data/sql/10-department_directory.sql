-- department_directory: hot-swappable routing master (D001..D020).
-- Mirrors csv/department_directory.csv. D020 is the generic routing fallback.
-- Sandbox Safe Outbox: is_real_contact stays FALSE so no demo message leaves the system.
CREATE TABLE IF NOT EXISTS department_directory (
    department_id        VARCHAR(16)  PRIMARY KEY,          -- D001..D020
    department_name      TEXT         NOT NULL,
    service_scope        TEXT         NOT NULL,
    jurisdiction_type    TEXT         NOT NULL DEFAULT 'District-wide',
    jurisdiction_mapping TEXT         NOT NULL,
    contact_email_demo   TEXT         NOT NULL,
    contact_channel      TEXT         NOT NULL,
    mock_webhook_id      TEXT         NOT NULL,
    is_real_contact      BOOLEAN      NOT NULL DEFAULT FALSE,
    notes                TEXT,
    updated_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
