-- Resolution layer: department work/inspection/referral tasks.
-- The AI never does field work; it files a TASK the responsible department
-- executes. Marking a task 'done' triggers the AI confirmation + close step.
-- Additive migration. DO NOT auto-apply to live RDS (coordinated deploy only).
CREATE TABLE IF NOT EXISTS department_tasks (
    task_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grievance_id   VARCHAR(24) NOT NULL REFERENCES grievances(grievance_id),
    department_id  VARCHAR(16) NOT NULL REFERENCES department_directory(department_id),
    action_type    TEXT NOT NULL CHECK (action_type IN (
                       'inspection', 'repair', 'verification', 'referral', 'review'
                   )),
    status         TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
                       'pending', 'in_progress', 'done', 'blocked'
                   )),
    assigned_officer TEXT,
    due_at         TIMESTAMPTZ,
    notes          TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dept_tasks_grievance ON department_tasks(grievance_id);
CREATE INDEX IF NOT EXISTS idx_dept_tasks_dept_status ON department_tasks(department_id, status);
CREATE INDEX IF NOT EXISTS idx_dept_tasks_status ON department_tasks(status);
