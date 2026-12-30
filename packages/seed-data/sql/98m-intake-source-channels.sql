-- Expand sources without rewriting existing drafts or changing their tokens.
ALTER TABLE intake_drafts DROP CONSTRAINT IF EXISTS intake_drafts_channel_check;
ALTER TABLE intake_drafts ADD CONSTRAINT intake_drafts_channel_check
    CHECK (channel IN ('WEB','APP','WHATSAPP','EMAIL','TELEGRAM','MCP','VOICE')) NOT VALID;
ALTER TABLE intake_drafts VALIDATE CONSTRAINT intake_drafts_channel_check;
