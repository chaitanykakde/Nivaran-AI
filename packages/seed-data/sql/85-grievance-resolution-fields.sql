-- Resolution layer: additive grievance columns. All NULL/defaulted so the
-- Part 1 + Component 2/3 API contract stays backward-compatible.
-- DO NOT auto-apply to live RDS (coordinated deploy only).

-- AI | HUMAN -- which path solved (or is solving) the grievance.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS solver_path TEXT
    CHECK (solver_path IS NULL OR solver_path IN ('AI', 'HUMAN'));

-- True when the grievance is (or must be) handled on the human queue.
-- Derived from routing_lane = 'HUMAN_QUEUE' where already encoded.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS human_review BOOLEAN NOT NULL DEFAULT FALSE;

-- True only when the AI auto-closed after citizen confirmation.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS ai_auto_closed BOOLEAN NOT NULL DEFAULT FALSE;

-- AI_SYSTEM | HUMAN_OFFICER -- who performed the closing action.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS resolution_actor TEXT
    CHECK (resolution_actor IS NULL OR resolution_actor IN ('AI_SYSTEM', 'HUMAN_OFFICER'));

-- Citizen's satisfaction response to the resolution.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS citizen_feedback TEXT NOT NULL DEFAULT 'NONE'
    CHECK (citizen_feedback IN ('SATISFIED', 'PARTIALLY', 'NOT_SATISFIED', 'NONE'));

-- The department task currently driving this grievance's resolution.
ALTER TABLE grievances ADD COLUMN IF NOT EXISTS department_task_id UUID
    REFERENCES department_tasks(task_id);

-- Backfill human_review from the already-encoded routing lane.
UPDATE grievances
SET human_review = TRUE
WHERE human_review = FALSE AND routing_lane = 'HUMAN_QUEUE';

CREATE INDEX IF NOT EXISTS idx_grievances_solver_path ON grievances(solver_path);
CREATE INDEX IF NOT EXISTS idx_grievances_human_review ON grievances(human_review);
