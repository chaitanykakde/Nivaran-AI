-- First-class incident address + nearby landmark for intake drafts and grievances.
-- broad_location_locality stays as the composed field Component 2 / officer UI already read.

ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS address TEXT;
ALTER TABLE intake_drafts ADD COLUMN IF NOT EXISTS nearby_landmark TEXT;

ALTER TABLE grievances ADD COLUMN IF NOT EXISTS address TEXT;
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS nearby_landmark TEXT;
