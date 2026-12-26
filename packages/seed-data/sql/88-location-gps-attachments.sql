-- GPS coordinates + optional citizen photo attachments.
-- locality / address / nearby_landmark stay first-class and are never nulled
-- just because a sibling location field is empty.

ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS location_source VARCHAR(24);

ALTER TABLE grievances ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS location_source VARCHAR(24);

CREATE TABLE IF NOT EXISTS grievance_attachments (
    id UUID PRIMARY KEY,
    draft_id UUID NULL REFERENCES intake_drafts(draft_id),
    grievance_id VARCHAR(64) NULL REFERENCES grievances(grievance_id),
    storage_key TEXT NOT NULL,
    mime_type VARCHAR(64) NOT NULL,
    size_bytes INTEGER NOT NULL,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_grievance_attachments_draft
    ON grievance_attachments(draft_id);
CREATE INDEX IF NOT EXISTS idx_grievance_attachments_grievance
    ON grievance_attachments(grievance_id);
