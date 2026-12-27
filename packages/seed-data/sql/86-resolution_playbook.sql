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
SELECT defaults.category_id, defaults.action_type, c.responsible_department_id,
       c.sla_days, defaults.close_rule, defaults.ai_closeable
FROM (VALUES
    ('C001', 'repair', 'citizen_confirmation', TRUE),
    ('C002', 'repair', 'citizen_confirmation', TRUE),
    ('C003', 'repair', 'citizen_confirmation', TRUE),
    ('C004', 'inspection', 'citizen_confirmation', TRUE),
    ('C005', 'inspection', 'citizen_confirmation', TRUE),
    ('C006', 'repair', 'citizen_confirmation', TRUE),
    ('C007', 'repair', 'citizen_confirmation', TRUE),
    ('C008', 'repair', 'citizen_confirmation', TRUE),
    ('C009', 'repair', 'citizen_confirmation', TRUE),
    ('C010', 'referral', 'human_only', FALSE),
    ('C011', 'inspection', 'citizen_confirmation', TRUE),
    ('C012', 'inspection', 'citizen_confirmation', TRUE),
    ('C013', 'verification', 'citizen_confirmation', TRUE),
    ('C014', 'verification', 'citizen_confirmation', TRUE),
    ('C015', 'inspection', 'citizen_confirmation', TRUE),
    ('C016', 'inspection', 'citizen_confirmation', TRUE),
    ('C017', 'referral', 'human_only', FALSE),
    ('C018', 'referral', 'human_only', FALSE),
    ('C019', 'verification', 'citizen_confirmation', TRUE),
    ('C020', 'inspection', 'citizen_confirmation', TRUE),
    ('C021', 'inspection', 'citizen_confirmation', TRUE),
    ('C022', 'verification', 'citizen_confirmation', TRUE),
    ('C023', 'repair', 'citizen_confirmation', TRUE),
    ('C024', 'verification', 'citizen_confirmation', TRUE),
    ('C025', 'verification', 'citizen_confirmation', TRUE),
    ('C026', 'referral', 'human_only', FALSE),
    ('C027', 'inspection', 'citizen_confirmation', TRUE),
    ('C028', 'review', 'citizen_confirmation', TRUE),
    ('C029', 'review', 'citizen_confirmation', TRUE),
    ('C030', 'referral', 'human_only', FALSE)
) AS defaults(category_id, action_type, close_rule, ai_closeable)
JOIN category_master c ON c.category_id = defaults.category_id
ON CONFLICT (category_id) DO UPDATE SET
    action_type = EXCLUDED.action_type,
    department_id = EXCLUDED.department_id,
    default_sla_days = EXCLUDED.default_sla_days,
    close_rule = EXCLUDED.close_rule,
    ai_closeable = EXCLUDED.ai_closeable,
    updated_at = NOW();
