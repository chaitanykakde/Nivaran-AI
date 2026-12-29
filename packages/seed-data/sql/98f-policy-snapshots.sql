-- Sidecar policy registry. Existing catalogs, cases and original history stay intact.
CREATE TABLE IF NOT EXISTS policy_versions (
    version text PRIMARY KEY CHECK (version IN ('V2','V3','V4')),
    checksum text NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
    document jsonb NOT NULL CHECK (
        jsonb_typeof(document)='object' AND document ? 'version' AND document->>'version'=version
        AND document ? 'files' AND jsonb_typeof(document->'files')='object'
        AND (document->'files') ?& ARRAY['department_directory.csv','grievance_category_master.csv','local_rules.csv','fields.csv']
    ),
    counts jsonb NOT NULL CHECK (jsonb_typeof(counts)='object'),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS policy_import_runs (
    import_id uuid PRIMARY KEY,
    version text NOT NULL CHECK (version IN ('V2','V3','V4')),
    requested_by text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('VALIDATED','REJECTED','CONFLICT')),
    checksum text,
    issues jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(issues)='array'),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS policy_activations (
    activation_id uuid PRIMARY KEY,
    version text NOT NULL UNIQUE REFERENCES policy_versions(version),
    previous_version text REFERENCES policy_versions(version),
    generation integer NOT NULL UNIQUE CHECK (generation > 0),
    requested_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (activation_id,version,generation)
);

CREATE TABLE IF NOT EXISTS policy_active (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    version text REFERENCES policy_versions(version),
    generation integer NOT NULL DEFAULT 0 CHECK (generation >= 0),
    activation_id uuid,
    CHECK ((version IS NULL AND activation_id IS NULL AND generation=0)
        OR (version IS NOT NULL AND activation_id IS NOT NULL AND generation>0)),
    FOREIGN KEY (activation_id,version,generation)
        REFERENCES policy_activations(activation_id,version,generation)
);
-- NULL means the unchanged, unmanaged legacy catalog (normally original V1).
INSERT INTO policy_active(singleton) VALUES (true) ON CONFLICT DO NOTHING;

-- Durable application outbox; consumed when runtime integration is implemented.
-- Keeping this separate prevents legacy dispatchers from claiming an unknown event.
CREATE TABLE IF NOT EXISTS policy_application_jobs (
    activation_id uuid PRIMARY KEY REFERENCES policy_activations(activation_id),
    status text NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','RUNNING','COMPLETE','FAILED')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts>=0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_policy_application_pending
    ON policy_application_jobs(created_at) WHERE status='PENDING';
CREATE INDEX IF NOT EXISTS idx_policy_import_history ON policy_import_runs(created_at DESC);

CREATE OR REPLACE FUNCTION policy_registry_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Policy snapshots and audit events are immutable' USING ERRCODE='55000';
END;
$$;

DROP TRIGGER IF EXISTS policy_version_immutable ON policy_versions;
CREATE TRIGGER policy_version_immutable BEFORE UPDATE OR DELETE ON policy_versions
    FOR EACH ROW EXECUTE FUNCTION policy_registry_immutable();
DROP TRIGGER IF EXISTS policy_import_immutable ON policy_import_runs;
CREATE TRIGGER policy_import_immutable BEFORE UPDATE OR DELETE ON policy_import_runs
    FOR EACH ROW EXECUTE FUNCTION policy_registry_immutable();
DROP TRIGGER IF EXISTS policy_activation_immutable ON policy_activations;
CREATE TRIGGER policy_activation_immutable BEFORE UPDATE OR DELETE ON policy_activations
    FOR EACH ROW EXECUTE FUNCTION policy_registry_immutable();
