-- Core extensions for Part 1.
-- pgcrypto -> gen_random_uuid() for draft ids; vector -> pgvector embeddings.
-- Runs after 00-enable-pgvector.sql (which also enables `vector`); both are idempotent.
-- Current PostgreSQL provides its own gen_random_uuid(). This project uses no
-- other pgcrypto functions; retain the extension where available without
-- blocking a portable local PostgreSQL build that already provides UUIDs.
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name='pgcrypto') THEN
        CREATE EXTENSION IF NOT EXISTS pgcrypto;
    ELSIF to_regprocedure('pg_catalog.gen_random_uuid()') IS NULL THEN
        RAISE EXCEPTION 'A secure PostgreSQL gen_random_uuid() implementation is required';
    END IF;
END $$;
CREATE EXTENSION IF NOT EXISTS vector;
