-- Link grievances to a registered citizen (nullable, opt-in).
--
-- At intake, if a valid citizen session (Bearer citizen JWT) is present on the
-- request, the grievance is stamped with citizen_id. Anonymous submissions leave
-- it NULL and stay fully reachable by the tracking number (grievance_id +
-- receipt_token). A logged-in citizen can also "claim" a past anonymous ticket
-- by presenting its receipt_token once (POST /api/citizen/grievances/{id}/claim).
--
-- NOTE: forward migration. Depends on 45-citizens.sql (citizens table). Do NOT
-- apply to the live RDS as part of this change.

ALTER TABLE grievances
    ADD COLUMN IF NOT EXISTS citizen_id UUID REFERENCES citizens(citizen_id);

-- "All my grievances" lookup for a logged-in citizen.
CREATE INDEX IF NOT EXISTS idx_grievances_citizen ON grievances(citizen_id);
