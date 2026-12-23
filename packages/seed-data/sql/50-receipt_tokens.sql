-- receipt_tokens: one-time guest receipt handles for Confirm/Dispute.
-- Only the SHA-256 hash is stored; the raw receipt_token is shown to the citizen once.
CREATE TABLE IF NOT EXISTS receipt_tokens (
    id           BIGSERIAL   PRIMARY KEY,
    grievance_id VARCHAR(24) NOT NULL REFERENCES grievances(grievance_id),
    token_hash   CHAR(64)    NOT NULL UNIQUE,                -- SHA-256 hex; never the raw token
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at   TIMESTAMPTZ NOT NULL DEFAULT NOW() + INTERVAL '90 days',
    revoked      BOOLEAN     NOT NULL DEFAULT FALSE
);

-- Constant-time-ish lookup path for hashed receipt_token verification.
CREATE INDEX IF NOT EXISTS idx_receipt_token_hash ON receipt_tokens(token_hash);
