-- Core extensions for Part 1.
-- pgcrypto -> gen_random_uuid() for draft ids; vector -> pgvector embeddings.
-- Runs after 00-enable-pgvector.sql (which also enables `vector`); both are idempotent.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;
