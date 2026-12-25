"""Department-task model + the resolution-layer enums.

A ``DepartmentTask`` is the unit of field work the resolution layer creates: the
AI never does field work, it records the work order a department must execute.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

# ---- Department task lifecycle -------------------------------------------------
TASK_PENDING = "pending"
TASK_IN_PROGRESS = "in_progress"
TASK_DONE = "done"
TASK_BLOCKED = "blocked"
TASK_STATUSES: frozenset[str] = frozenset({TASK_PENDING, TASK_IN_PROGRESS, TASK_DONE, TASK_BLOCKED})

#: Allowed status transitions. A DONE task is terminal for the department; the
#: resolution layer then drives citizen confirmation / closure.
TASK_TRANSITIONS: dict[str, frozenset[str]] = {
    TASK_PENDING: frozenset({TASK_IN_PROGRESS, TASK_DONE, TASK_BLOCKED}),
    TASK_IN_PROGRESS: frozenset({TASK_DONE, TASK_BLOCKED}),
    TASK_BLOCKED: frozenset({TASK_IN_PROGRESS, TASK_DONE}),
    TASK_DONE: frozenset(),
}

# ---- Who acted / solver path ---------------------------------------------------
ACTOR_AI_SYSTEM = "AI_SYSTEM"
ACTOR_HUMAN_OFFICER = "HUMAN_OFFICER"
RESOLUTION_ACTORS: frozenset[str] = frozenset({ACTOR_AI_SYSTEM, ACTOR_HUMAN_OFFICER})

SOLVER_PATH_AI = "AI"
SOLVER_PATH_HUMAN = "HUMAN"

# ---- Citizen feedback on the resolution ---------------------------------------
FEEDBACK_SATISFIED = "SATISFIED"
FEEDBACK_PARTIALLY = "PARTIALLY"
FEEDBACK_NOT_SATISFIED = "NOT_SATISFIED"
FEEDBACK_NONE = "NONE"
CITIZEN_FEEDBACK_VALUES: frozenset[str] = frozenset(
    {FEEDBACK_SATISFIED, FEEDBACK_PARTIALLY, FEEDBACK_NOT_SATISFIED, FEEDBACK_NONE}
)


def can_transition(current: str, target: str) -> bool:
    return target in TASK_TRANSITIONS.get(current, frozenset())


@dataclass
class DepartmentTask:
    """A work/inspection/referral order handed to the responsible department."""

    task_id: str
    grievance_id: str
    department_id: str
    action_type: str
    status: str = TASK_PENDING
    assigned_officer: str | None = None
    due_at: datetime | None = None
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def as_dict(self) -> dict:
        out = asdict(self)
        for key in ("due_at", "created_at", "updated_at"):
            value = out.get(key)
            if isinstance(value, datetime):
                out[key] = value.isoformat()
        return out


__all__ = [
    "DepartmentTask",
    "can_transition",
    "TASK_PENDING",
    "TASK_IN_PROGRESS",
    "TASK_DONE",
    "TASK_BLOCKED",
    "TASK_STATUSES",
    "TASK_TRANSITIONS",
    "ACTOR_AI_SYSTEM",
    "ACTOR_HUMAN_OFFICER",
    "RESOLUTION_ACTORS",
    "SOLVER_PATH_AI",
    "SOLVER_PATH_HUMAN",
    "FEEDBACK_SATISFIED",
    "FEEDBACK_PARTIALLY",
    "FEEDBACK_NOT_SATISFIED",
    "FEEDBACK_NONE",
    "CITIZEN_FEEDBACK_VALUES",
]
