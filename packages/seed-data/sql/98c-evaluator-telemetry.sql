CREATE TABLE IF NOT EXISTS telemetry_aliases (
    grievance_id text PRIMARY KEY,
    alias text NOT NULL UNIQUE DEFAULT ('ANON-' || upper(replace(gen_random_uuid()::text, '-', '')))
);

CREATE TABLE IF NOT EXISTS telemetry_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scope_id text NOT NULL,
    source_key text NOT NULL,
    occurred_at timestamptz NOT NULL,
    event jsonb NOT NULL,
    UNIQUE (scope_id, source_key)
);

CREATE INDEX IF NOT EXISTS idx_telemetry_events_scope_cursor
    ON telemetry_events(scope_id, event_id);
