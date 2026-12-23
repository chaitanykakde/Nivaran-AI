-- identity_vault: isolated, encrypted contact store for logged-in / WhatsApp users.
-- Deliberately NOT referenced by grievances so identity stays decoupled from case data.
CREATE TABLE IF NOT EXISTS identity_vault (
    id                 BIGSERIAL   PRIMARY KEY,
    subject_ref        TEXT        NOT NULL UNIQUE,          -- opaque session/user/WhatsApp ref
    encrypted_identity BYTEA       NOT NULL,                 -- KMS-wrapped ciphertext; no plaintext PII
    kms_key_id         TEXT,
    ext_metadata       JSONB       NOT NULL DEFAULT '{}',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
