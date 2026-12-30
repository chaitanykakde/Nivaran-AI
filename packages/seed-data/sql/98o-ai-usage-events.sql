CREATE TABLE IF NOT EXISTS ai_usage_events (
  id bigserial PRIMARY KEY, event_key uuid NOT NULL UNIQUE, run_id uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  grievance_id text, incident_id text, policy_version text,
  stage text NOT NULL, provider text NOT NULL, model_id text NOT NULL,
  prompt_tokens integer, cached_tokens integer, completion_tokens integer,
  audio_seconds numeric(10,2), cost_usd numeric(18,9), cost_inr numeric(18,7),
  latency_ms integer NOT NULL, cache_hit boolean NOT NULL DEFAULT false,
  status text NOT NULL, langfuse_trace_url text, recovered_429 boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS ai_usage_time_idx ON ai_usage_events(created_at DESC);
CREATE INDEX IF NOT EXISTS ai_usage_stage_idx ON ai_usage_events(stage,created_at DESC);
CREATE INDEX IF NOT EXISTS ai_usage_incident_idx ON ai_usage_events(incident_id);
CREATE INDEX IF NOT EXISTS ai_usage_grievance_idx ON ai_usage_events(grievance_id);
CREATE INDEX IF NOT EXISTS ai_usage_run_idx ON ai_usage_events(run_id);
CREATE OR REPLACE FUNCTION reject_usage_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'Usage events are append-only';
END;
$$;
DROP TRIGGER IF EXISTS ai_usage_immutable ON ai_usage_events;
CREATE TRIGGER ai_usage_immutable BEFORE UPDATE OR DELETE ON ai_usage_events
FOR EACH ROW EXECUTE FUNCTION reject_usage_change();

CREATE INDEX IF NOT EXISTS usage_grievance_draft_idx ON grievances(draft_id) WHERE draft_id IS NOT NULL;
