-- Keep the existing department permission role; add responsibility within it.
ALTER TABLE officer_accounts ADD COLUMN IF NOT EXISTS department_level text NOT NULL DEFAULT 'DUTY'
    CHECK (department_level IN ('DUTY','SUPERVISOR','SENIOR'));
ALTER TABLE escalation_owners ADD COLUMN IF NOT EXISTS user_id uuid REFERENCES officer_accounts(user_id);
