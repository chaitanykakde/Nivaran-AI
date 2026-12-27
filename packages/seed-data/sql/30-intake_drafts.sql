-- intake_drafts: ephemeral grievance drafts (24h TTL). Zero raw audio stored.
-- Clients do STT locally and POST scrubbed text only; stream_token kept as SHA-256 hash.
CREATE TABLE IF NOT EXISTS intake_drafts (
    draft_id                 UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    channel                  VARCHAR(24) NOT NULL CHECK (channel IN ('WEB','APP','WHATSAPP')),
    idempotency_key          VARCHAR(128) NOT NULL,
    status                   VARCHAR(24) NOT NULL DEFAULT 'DRAFT'
                                 CHECK (status IN ('DRAFT','NEEDS_INFO','AWAITING_CONFIRM','SUBMITTED','EXPIRED')),
    stream_token_hash        CHAR(64),                       -- SHA-256 hex of stream_token; never the raw token
    loop_round               SMALLINT    NOT NULL DEFAULT 0 CHECK (loop_round >= 0 AND loop_round <= 3),
    category_id              VARCHAR(16) REFERENCES category_master(category_id),
    responsible_department_id VARCHAR(16) REFERENCES department_directory(department_id),
    broad_location_taluka    TEXT,
    broad_location_locality  TEXT,
    urgency                  VARCHAR(16) NOT NULL DEFAULT 'MEDIUM'
                                 CHECK (urgency IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    privacy_mode             VARCHAR(16) NOT NULL DEFAULT 'ANONYMOUS'
                                 CHECK (privacy_mode IN ('ANONYMOUS','MASKED_RELAY','IDENTIFIED')),
    anon_relay_token         TEXT,                           -- ANON-xxx blind relay handle
    scrubbed_summary         TEXT,
    scrubbed_text            TEXT,
    geo_coords               JSONB,
    pending_questions        JSONB       NOT NULL DEFAULT '[]',
    missing_fields           JSONB       NOT NULL DEFAULT '[]',
    ext_metadata             JSONB       NOT NULL DEFAULT '{}',
    embedding                vector(1536),                   -- nullable/unused during Part 1 drafts
    created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at               TIMESTAMPTZ NOT NULL DEFAULT NOW() + INTERVAL '24 hours',
    -- Idempotent intake: one draft per (channel, idempotency_key).
    UNIQUE (channel, idempotency_key)
);

-- Partial index to sweep/serve only live drafts cheaply (skips terminal rows).
CREATE INDEX IF NOT EXISTS idx_drafts_active ON intake_drafts(expires_at)
    WHERE status NOT IN ('SUBMITTED','EXPIRED');

-- Fast stream_token auth lookups.
CREATE INDEX IF NOT EXISTS idx_drafts_stream_hash ON intake_drafts(stream_token_hash);
