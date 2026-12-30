-- Existing accounts remain valid. Only new website sign-ups provide contact details.
ALTER TABLE citizens ADD COLUMN IF NOT EXISTS full_name text;
ALTER TABLE citizens ADD COLUMN IF NOT EXISTS mobile_number text;

-- Keep filing-time contact details out of the case, outbox and audit payloads.
CREATE TABLE IF NOT EXISTS grievance_citizen_contacts (
    grievance_id text PRIMARY KEY REFERENCES grievances(grievance_id) ON DELETE CASCADE,
    full_name text NOT NULL,
    mobile_number text NOT NULL
);

-- Reassess privacy when a grievance is routed, reclassified or grouped.
CREATE OR REPLACE VIEW grievance_contact_flags AS
SELECT g.grievance_id, g.incident_id,
       (g.privacy_mode IS DISTINCT FROM 'IDENTIFIED' OR privacy.protected) AS withheld,
       privacy.protected
FROM grievances g
CROSS JOIN LATERAL (
    SELECT (g.privacy_mode IS NOT DISTINCT FROM 'MASKED_RELAY'
        OR g.anon_relay_token IS NOT NULL
        OR g.sensitive OR g.identity_hiding
        OR COALESCE(g.ext_metadata->>'misconduct' = 'true', false)
        OR EXISTS (
            SELECT 1 FROM category_master c
            WHERE (c.category_id = g.category_id OR c.category_id = ANY(g.secondary_category_ids))
              AND (c.sensitive OR c.identity_hiding OR c.category_id IN ('C010','C017','C018','C026','C030'))
        )) AS protected
) privacy
WHERE NOT g.is_historical;
