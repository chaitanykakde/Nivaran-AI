-- Add stable T001–T016 ids while keeping taluka_name as the Part 1 PK.
ALTER TABLE talukas ADD COLUMN IF NOT EXISTS taluka_id TEXT;
ALTER TABLE talukas ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

UPDATE talukas SET taluka_id = CASE taluka_name
    WHEN 'Ardhapur' THEN 'T001'
    WHEN 'Bhokar' THEN 'T002'
    WHEN 'Biloli' THEN 'T003'
    WHEN 'Degloor' THEN 'T004'
    WHEN 'Dharmabad' THEN 'T005'
    WHEN 'Hadgaon' THEN 'T006'
    WHEN 'Himayatnagar' THEN 'T007'
    WHEN 'Kandhar' THEN 'T008'
    WHEN 'Kinwat' THEN 'T009'
    WHEN 'Loha' THEN 'T010'
    WHEN 'Mahur' THEN 'T011'
    WHEN 'Mudkhed' THEN 'T012'
    WHEN 'Mukhed' THEN 'T013'
    WHEN 'Naigaon' THEN 'T014'
    WHEN 'Nanded' THEN 'T015'
    WHEN 'Umri' THEN 'T016'
    ELSE taluka_id
END
WHERE taluka_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_talukas_taluka_id ON talukas(taluka_id);
