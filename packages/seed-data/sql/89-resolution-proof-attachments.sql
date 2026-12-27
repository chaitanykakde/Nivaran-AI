-- Support department completion proof photos uploaded to S3 after 2 citizen disputes.
-- Citizen intake photos default to kind = 'citizen'; officer completion photos use kind = 'resolution_proof'.

ALTER TABLE grievance_attachments
    ADD COLUMN IF NOT EXISTS kind VARCHAR(32) NOT NULL DEFAULT 'citizen';

ALTER TABLE grievance_attachments
    ADD COLUMN IF NOT EXISTS uploaded_by VARCHAR(128) NULL;

ALTER TABLE grievance_attachments
    ADD COLUMN IF NOT EXISTS caption TEXT NULL;

CREATE INDEX IF NOT EXISTS idx_grievance_attachments_grievance_kind
    ON grievance_attachments(grievance_id, kind);
