CREATE TABLE IF NOT EXISTS officer_accounts (
    user_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username       TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL CHECK (role IN ('OFFICER', 'SUPER_ADMIN_READONLY')),
    department_id  TEXT REFERENCES department_directory(department_id),
    taluka_scope   TEXT,
    can_view_sensitive BOOLEAN NOT NULL DEFAULT FALSE,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_super_admin_scope CHECK (
        (role = 'SUPER_ADMIN_READONLY' AND department_id IS NULL AND taluka_scope IS NULL)
        OR (role = 'OFFICER' AND department_id IS NOT NULL)
    )
);

-- Read-only role for Super Admin analytics. Password is set by migrate/seed from env.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nivaran_readonly') THEN
        CREATE ROLE nivaran_readonly NOLOGIN;
    END IF;
END $$;

GRANT SELECT ON ALL TABLES IN SCHEMA public TO nivaran_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO nivaran_readonly;
