-- Local/dev bootstrap: enable pgvector on Postgres 16.
-- Grievance DDL lands in later migrations. Do not store raw Web/App audio.
CREATE EXTENSION IF NOT EXISTS vector;
