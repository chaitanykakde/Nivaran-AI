-- Resolution playbook as DATA. Mirrors nivaran_resolution.playbook.PLAYBOOK
-- (the authoritative in-process table). Seeded here so analytics / joins can
-- read the recipe in SQL. action_type + close_rule + ai_closeable are policy;
-- department_id + default_sla_days mirror category_master.
-- DO NOT auto-apply to live RDS (coordinated deploy only).
CREATE TABLE IF NOT EXISTS resolution_playbook (
    category_id      VARCHAR(16) PRIMARY KEY REFERENCES category_master(category_id),
    action_type      TEXT NOT NULL CHECK (action_type IN (
                         'inspection', 'repair', 'verification', 'referral', 'review'
                     )),
    department_id    VARCHAR(16) NOT NULL REFERENCES department_directory(department_id),
    default_sla_days SMALLINT NOT NULL CHECK (default_sla_days > 0),
    close_rule       TEXT NOT NULL CHECK (close_rule IN ('citizen_confirmation', 'human_only')),
    ai_closeable     BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO resolution_playbook
    (category_id, action_type, department_id, default_sla_days, close_rule, ai_closeable)
VALUES
    ('C001', 'repair', 'D001', 5, 'citizen_confirmation', TRUE),
    ('C002', 'repair', 'D001', 7, 'citizen_confirmation', TRUE),
    ('C003', 'repair', 'D002', 3, 'citizen_confirmation', TRUE),
    ('C004', 'inspection', 'D002', 5, 'citizen_confirmation', TRUE),
    ('C005', 'inspection', 'D002', 2, 'citizen_confirmation', TRUE),
    ('C006', 'repair', 'D003', 2, 'citizen_confirmation', TRUE),
    ('C007', 'repair', 'D003', 4, 'citizen_confirmation', TRUE),
    ('C008', 'repair', 'D003', 2, 'citizen_confirmation', TRUE),
    ('C009', 'repair', 'D005', 5, 'citizen_confirmation', TRUE),
    ('C010', 'referral', 'D005', 1, 'human_only', FALSE),
    ('C011', 'inspection', 'D004', 5, 'citizen_confirmation', TRUE),
    ('C012', 'inspection', 'D004', 2, 'citizen_confirmation', TRUE),
    ('C013', 'verification', 'D006', 10, 'citizen_confirmation', TRUE),
    ('C014', 'verification', 'D006', 15, 'citizen_confirmation', TRUE),
    ('C015', 'inspection', 'D007', 7, 'citizen_confirmation', TRUE),
    ('C016', 'inspection', 'D008', 7, 'citizen_confirmation', TRUE),
    ('C017', 'referral', 'D017', 1, 'human_only', FALSE),
    ('C018', 'referral', 'D018', 1, 'human_only', FALSE),
    ('C019', 'verification', 'D010', 10, 'citizen_confirmation', TRUE),
    ('C020', 'inspection', 'D011', 7, 'citizen_confirmation', TRUE),
    ('C021', 'inspection', 'D012', 5, 'citizen_confirmation', TRUE),
    ('C022', 'verification', 'D013', 7, 'citizen_confirmation', TRUE),
    ('C023', 'repair', 'D013', 5, 'citizen_confirmation', TRUE),
    ('C024', 'verification', 'D014', 3, 'citizen_confirmation', TRUE),
    ('C025', 'verification', 'D015', 7, 'citizen_confirmation', TRUE),
    ('C026', 'referral', 'D016', 1, 'human_only', FALSE),
    ('C027', 'inspection', 'D019', 1, 'citizen_confirmation', TRUE),
    ('C028', 'review', 'D020', 3, 'citizen_confirmation', TRUE),
    ('C029', 'review', 'D020', 5, 'citizen_confirmation', TRUE),
    ('C030', 'referral', 'D004', 3, 'human_only', FALSE)
ON CONFLICT (category_id) DO UPDATE SET
    action_type = EXCLUDED.action_type,
    department_id = EXCLUDED.department_id,
    default_sla_days = EXCLUDED.default_sla_days,
    close_rule = EXCLUDED.close_rule,
    ai_closeable = EXCLUDED.ai_closeable,
    updated_at = NOW();
