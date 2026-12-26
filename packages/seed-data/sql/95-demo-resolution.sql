-- Synthetic data only. The API cannot authorize these actions.
CREATE TABLE IF NOT EXISTS demo_service_directory (
    entry_id TEXT PRIMARY KEY,
    public_phone TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS demo_resolution_authorizations (
    grievance_id TEXT PRIMARY KEY REFERENCES grievances(grievance_id),
    entry_id TEXT NOT NULL REFERENCES demo_service_directory(entry_id),
    approved_phone TEXT NOT NULL,
    applied_at TIMESTAMPTZ
);
