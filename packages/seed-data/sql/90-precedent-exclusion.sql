-- Keep a resolved case out of RAG evidence without deleting it or its audit trail.
-- Used for test-cleanup closures whose resolution text describes no real action.
ALTER TABLE grievances
    ADD COLUMN IF NOT EXISTS precedent_excluded BOOLEAN NOT NULL DEFAULT FALSE;
