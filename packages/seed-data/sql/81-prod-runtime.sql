-- Production runtime: outbox relay marker + RESOLVED-only RAG indexes.
ALTER TABLE outbox_events ADD COLUMN IF NOT EXISTS relayed_at TIMESTAMPTZ;

DROP INDEX IF EXISTS idx_grv_rag_resolved;
CREATE INDEX IF NOT EXISTS idx_grv_rag_resolved
    ON grievances (category_id, taluka_id)
    WHERE status = 'RESOLVED'
      AND embedding IS NOT NULL
      AND identity_hiding = FALSE
      AND sensitive = FALSE;

DROP INDEX IF EXISTS idx_grv_embedding_hnsw;
CREATE INDEX IF NOT EXISTS idx_grv_embedding_hnsw
    ON grievances USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE status = 'RESOLVED' AND embedding IS NOT NULL;

DROP INDEX IF EXISTS idx_grv_complaint_trgm;
CREATE INDEX IF NOT EXISTS idx_grv_complaint_trgm
    ON grievances USING gin (complaint_text gin_trgm_ops)
    WHERE status = 'RESOLVED';

CREATE INDEX IF NOT EXISTS idx_outbox_unrelayed
    ON outbox_events (created_at ASC)
    WHERE status = 'PENDING' AND relayed_at IS NULL;
