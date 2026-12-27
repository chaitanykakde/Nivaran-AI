-- talukas: normalized lookup for the 16 sample talukas in the synthetic history.
-- taluka_name is the natural join key used by mock_grievance_history.csv.
CREATE TABLE IF NOT EXISTS talukas (
    taluka_name TEXT PRIMARY KEY,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
