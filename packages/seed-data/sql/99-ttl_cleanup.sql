-- 24h draft TTL cleanup.
-- Reusable DELETE run by a daily scheduled job (e.g. cron / EventBridge -> Lambda).
-- Removes expired drafts that never became grievances. Submitted drafts are retained
-- (they are referenced by grievances.draft_id); EXPIRED rows are swept here too.
-- Not auto-run at init; this file documents the canonical cleanup statement.
DELETE FROM intake_drafts
WHERE status NOT IN ('SUBMITTED')
  AND expires_at < NOW();
