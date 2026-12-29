ALTER TABLE official_dept_notices
    ADD COLUMN IF NOT EXISTS match_terms text[] NOT NULL DEFAULT '{}';

CREATE INDEX IF NOT EXISTS idx_notice_active_categories
    ON official_dept_notices USING gin(category_ids) WHERE status='ACTIVE';

ALTER TABLE notice_sync_runs
    ADD COLUMN IF NOT EXISTS requested_source_id text REFERENCES department_notice_sources(source_id);
