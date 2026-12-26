-- Forward-compatible Component 2/3 columns on the unified grievances table.
-- Live Part 1 PK stays VARCHAR GRV-YYYY-NNNNNN. Historical rows keep
-- legacy_source_id = GRV-00001..GRV-00800.

ALTER TABLE grievances ADD COLUMN IF NOT EXISTS incident_id UUID;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS taluka_id TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS complaint_text TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS resolution_text TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS is_historical BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS legacy_source_id TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS embedding_model TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS embedding_version TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS content_hash TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS occurred_at TIMESTAMPTZ;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS precedent_ids TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS precedent_scores JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS context_health TEXT NOT NULL DEFAULT 'OK';
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS routing_lane TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS routing_reason_code TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS dispute_count INT NOT NULL DEFAULT 0;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS sla_breached BOOLEAN NOT NULL DEFAULT FALSE;

-- Expand lifecycle CHECK to accept citizen statuses and architecture statuses.
ALTER TABLE grievances DROP CONSTRAINT IF EXISTS grievances_status_check;
ALTER TABLE grievances ADD CONSTRAINT grievances_status_check CHECK (status IN (
    'SUBMITTED','OPEN','IN_REVIEW','WAITING_ON_DEPT','PARTIALLY_RESOLVED',
    'RESOLVED','RESOLVED_PENDING_ACK','DISPUTED','REOPENED','CLOSED'
));

ALTER TABLE grievances DROP CONSTRAINT IF EXISTS grievances_context_health_check;
ALTER TABLE grievances ADD CONSTRAINT grievances_context_health_check CHECK (
    context_health IN ('OK','NOVEL_CASE','DEGRADED_VECTOR','DEGRADED_POLICY')
);

ALTER TABLE grievances DROP CONSTRAINT IF EXISTS grievances_routing_lane_check;
ALTER TABLE grievances ADD CONSTRAINT grievances_routing_lane_check CHECK (
    routing_lane IS NULL OR routing_lane IN ('HUMAN_QUEUE','AI_LANE')
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_grievances_legacy_source
    ON grievances(legacy_source_id) WHERE legacy_source_id IS NOT NULL;
