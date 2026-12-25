-- C1-C3 hardening: intake telemetry, compound flags, cluster evidence, RAG CLOSED parity.

ALTER TABLE intake_drafts DROP CONSTRAINT IF EXISTS intake_drafts_status_check;
ALTER TABLE intake_drafts ADD CONSTRAINT intake_drafts_status_check CHECK (
    status IN ('DRAFT','NEEDS_INFO','AWAITING_CONFIRM','SUBMITTED','EXPIRED','EXPIRED_TEST')
);

ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS language_code TEXT;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS detected_language TEXT;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS intake_confidence TEXT;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS location_confidence TEXT;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS needs_location_triage BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS clarification_attempts JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS intent TEXT;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS is_compound BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS secondary_category_ids TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS joint_work_order BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE grievances ADD COLUMN IF NOT EXISTS language_code TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS detected_language TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS intake_confidence TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS location_confidence TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS needs_location_triage BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS is_compound BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS secondary_category_ids TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS joint_work_order BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS best_active_cosine DOUBLE PRECISION;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS threshold_used DOUBLE PRECISION;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS cluster_decision TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS candidate_incident_id TEXT;

ALTER TABLE grievances DROP CONSTRAINT IF EXISTS grievances_status_check;
ALTER TABLE grievances ADD CONSTRAINT grievances_status_check CHECK (status IN (
    'SUBMITTED','OPEN','IN_REVIEW','WAITING_ON_DEPT','PARTIALLY_RESOLVED',
    'RESOLVED','RESOLVED_PENDING_ACK','DISPUTED','REOPENED','CLOSED'
));

DROP INDEX IF EXISTS idx_grv_rag_resolved;
CREATE INDEX IF NOT EXISTS idx_grv_rag_resolved
    ON grievances (category_id, taluka_id)
    WHERE status IN ('RESOLVED', 'CLOSED')
      AND embedding IS NOT NULL
      AND identity_hiding = FALSE
      AND sensitive = FALSE;

DROP INDEX IF EXISTS idx_grv_embedding_hnsw;
CREATE INDEX IF NOT EXISTS idx_grv_embedding_hnsw
    ON grievances USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE status IN ('RESOLVED', 'CLOSED') AND embedding IS NOT NULL;

DROP INDEX IF EXISTS idx_grv_complaint_trgm;
CREATE INDEX IF NOT EXISTS idx_grv_complaint_trgm
    ON grievances USING gin (complaint_text gin_trgm_ops)
    WHERE status IN ('RESOLVED', 'CLOSED');
