-- Only trusted demo tooling grants public access. Citizen input cannot register itself.
CREATE TABLE IF NOT EXISTS telemetry_publications (
    grievance_id varchar(24) PRIMARY KEY REFERENCES grievances(grievance_id) ON DELETE CASCADE,
    published_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz
);
