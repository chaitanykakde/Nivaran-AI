-- Citizen authentication layer (opt-in registered citizens).
--
-- Registered citizens can sign up, log in, and see/confirm their own grievances
-- WITHOUT re-entering the one-time receipt_token. Anonymous intake is unaffected
-- and keeps working via the tracking number (grievance_id + receipt_token).
--
-- Privacy: this table stores NO grievance PII. password_hash is PBKDF2-SHA256
-- (packages/db/nivaran_db/passwords.py) — never plaintext/reversible. Reset and
-- email-verification tokens are stored ONLY as SHA-256 hashes, with expiry and a
-- single-use flag (mirrors the receipt_tokens / stream_token invariant).
--
-- NOTE: forward migration. Do NOT apply to the live RDS as part of this change;
-- apply through the normal migrate step once the resolution layer lands.

CREATE TABLE IF NOT EXISTS citizens (
    citizen_id     UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    email          TEXT        NOT NULL UNIQUE,              -- normalized lowercase
    password_hash  TEXT        NOT NULL,                     -- pbkdf2_sha256$...; never plaintext
    is_verified    BOOLEAN     NOT NULL DEFAULT FALSE,
    -- Bumped on password reset to invalidate every outstanding citizen JWT
    -- (stateless-session epoch; the JWT carries this value as "sv").
    token_version  INTEGER     NOT NULL DEFAULT 1,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_citizens_email ON citizens(email);

-- One-time password-reset and email-verification handles.
-- Only the SHA-256 hash of the raw token is stored; the raw token is handed to
-- the pluggable Notifier (delivery deferred) and shown/sent to the citizen once.
CREATE TABLE IF NOT EXISTS citizen_auth_tokens (
    id          BIGSERIAL   PRIMARY KEY,
    citizen_id  UUID        NOT NULL REFERENCES citizens(citizen_id) ON DELETE CASCADE,
    purpose     VARCHAR(24) NOT NULL CHECK (purpose IN ('PASSWORD_RESET', 'EMAIL_VERIFY')),
    token_hash  CHAR(64)    NOT NULL UNIQUE,                 -- SHA-256 hex; never the raw token
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at  TIMESTAMPTZ NOT NULL,                        -- ~30 min for PASSWORD_RESET
    used_at     TIMESTAMPTZ                                  -- NULL until consumed (single-use)
);

CREATE INDEX IF NOT EXISTS idx_citizen_auth_tokens_hash ON citizen_auth_tokens(token_hash);
CREATE INDEX IF NOT EXISTS idx_citizen_auth_tokens_cid ON citizen_auth_tokens(citizen_id, purpose);
