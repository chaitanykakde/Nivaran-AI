CREATE TABLE IF NOT EXISTS department_notice_sources (
    source_id text PRIMARY KEY,
    issuer text NOT NULL,
    index_url text UNIQUE,
    allowed_hosts text[] NOT NULL DEFAULT '{}',
    department_ids text[] NOT NULL,
    taluka_ids text[] NOT NULL DEFAULT '{}',
    enabled boolean NOT NULL DEFAULT false,
    auto_publish boolean NOT NULL DEFAULT false,
    allow_auto_resolution boolean NOT NULL DEFAULT false,
    source_kind text NOT NULL CHECK (source_kind IN ('OFFICIAL','UPLOAD','FIXTURE')),
    updated_by text,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS notice_sync_runs (
    run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    trigger text NOT NULL CHECK (trigger IN ('DAILY','MANUAL','UPLOAD','FIXTURE')),
    requested_by text NOT NULL,
    status text NOT NULL DEFAULT 'QUEUED'
        CHECK (status IN ('QUEUED','RUNNING','COMPLETE','SYNC_DEGRADED')),
    scheduled_day date,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    finished_at timestamptz,
    summary jsonb NOT NULL DEFAULT '{}',
    upload_body bytea CHECK (octet_length(upload_body)<=5242880),
    upload_title text
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_notice_daily ON notice_sync_runs(scheduled_day) WHERE trigger='DAILY';

CREATE TABLE IF NOT EXISTS official_dept_notices (
    notice_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id text NOT NULL REFERENCES department_notice_sources(source_id),
    item_key text NOT NULL,
    revision integer NOT NULL CHECK (revision>0),
    run_id uuid NOT NULL REFERENCES notice_sync_runs(run_id),
    content_sha256 text NOT NULL,
    text_sha256 text,
    source_url text,
    title text NOT NULL,
    notice_type text CHECK (notice_type IN ('OUTAGE_NOTICE','SCHEDULE_ROUTINE','POLICY_CHANGE','FRAUD_ALERT')),
    summary_en text,
    citizen_next_steps text[] NOT NULL DEFAULT '{}',
    department_ids text[] NOT NULL DEFAULT '{}',
    category_ids text[] NOT NULL DEFAULT '{}',
    taluka_scope text[] NOT NULL DEFAULT '{}',
    effective_from timestamptz,
    valid_until timestamptz,
    auto_resolve_eligible boolean NOT NULL DEFAULT false,
    confidence double precision CHECK (confidence BETWEEN 0 AND 1),
    status text NOT NULL CHECK (status IN ('ACTIVE','PENDING_REVIEW','NEEDS_MANUAL_SUMMARY','IGNORED','REJECTED','EXPIRED','REVOKED','SUPERSEDED')),
    reviewed_by text,
    review_note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (valid_until IS NULL OR effective_from IS NULL OR valid_until>effective_from),
    UNIQUE (source_id,item_key,revision)
);
CREATE INDEX IF NOT EXISTS idx_notice_active_depts ON official_dept_notices USING gin(department_ids) WHERE status='ACTIVE';
CREATE INDEX IF NOT EXISTS idx_notice_content ON official_dept_notices(source_id,content_sha256);

CREATE TABLE IF NOT EXISTS official_notice_resolutions (
    grievance_id text NOT NULL REFERENCES grievances(grievance_id),
    incident_id uuid NOT NULL REFERENCES incidents(incident_id),
    work_round integer NOT NULL,
    citations jsonb NOT NULL,
    verified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (grievance_id,incident_id,work_round)
);
