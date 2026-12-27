-- Component 2/3 partial, HNSW, and officer-queue indexes.
CREATE INDEX IF NOT EXISTS idx_grv_rag_resolved
    ON grievances (category_id, taluka_id)
    WHERE status IN ('RESOLVED', 'CLOSED')
      AND embedding IS NOT NULL
      AND identity_hiding = FALSE
      AND sensitive = FALSE;

CREATE INDEX IF NOT EXISTS idx_grv_embedding_hnsw
    ON grievances USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE status IN ('RESOLVED', 'CLOSED') AND embedding IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_grv_complaint_trgm
    ON grievances USING gin (complaint_text gin_trgm_ops)
    WHERE status IN ('RESOLVED', 'CLOSED');

CREATE INDEX IF NOT EXISTS idx_inc_active_blocking
    ON incidents (taluka_id, category_id, status)
    WHERE status IN ('OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED', 'REOPENED')
      AND is_private_isolated = FALSE;

CREATE INDEX IF NOT EXISTS idx_inc_centroid_hnsw
    ON incidents USING hnsw (centroid_embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE status IN ('OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED', 'REOPENED')
      AND is_private_isolated = FALSE
      AND centroid_embedding IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_inc_resolved_grace
    ON incidents (taluka_id, category_id, resolved_at DESC)
    WHERE status = 'RESOLVED' AND resolved_at IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_grv_officer_queue
    ON grievances (responsible_department_id, taluka_id, status, sla_due_at ASC)
    WHERE status NOT IN ('RESOLVED', 'CLOSED');

CREATE INDEX IF NOT EXISTS idx_outbox_pending
    ON outbox_events (next_attempt_at ASC)
    WHERE status = 'PENDING';
