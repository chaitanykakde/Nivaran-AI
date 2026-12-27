"""Nivaran AI post-classification resolution layer.

Pure, offline-testable building blocks for turning a *classified* grievance into
a *solved* one: the resolution playbook (data), the department-task model, the
pluggable citizen notifier, a store boundary, and the deterministic AI/human
solver loop. A Postgres-backed store lives in services/resolution-worker.
"""

from __future__ import annotations

from .notifier import (
    AuditNotifier,
    NotificationRecord,
    Notifier,
    TEMPLATES,
)
from .playbook import (
    ACTION_TYPES,
    LOCKED_CATEGORY_IDS,
    PLAYBOOK,
    PlaybookEntry,
    get_resolution_playbook,
    is_ai_closeable,
)
from .solver import PolicyOutcome, ResolutionSolver, SolveOutcome
from .store import InMemoryResolutionStore, ResolutionStore
from .tasks import (
    ACTOR_AI_SYSTEM,
    ACTOR_HUMAN_OFFICER,
    CITIZEN_FEEDBACK_VALUES,
    DepartmentTask,
    TASK_BLOCKED,
    TASK_DONE,
    TASK_IN_PROGRESS,
    TASK_PENDING,
    TASK_STATUSES,
    can_transition,
)

__all__ = [
    "PlaybookEntry",
    "PLAYBOOK",
    "get_resolution_playbook",
    "is_ai_closeable",
    "ACTION_TYPES",
    "LOCKED_CATEGORY_IDS",
    "DepartmentTask",
    "can_transition",
    "TASK_PENDING",
    "TASK_IN_PROGRESS",
    "TASK_DONE",
    "TASK_BLOCKED",
    "TASK_STATUSES",
    "ACTOR_AI_SYSTEM",
    "ACTOR_HUMAN_OFFICER",
    "CITIZEN_FEEDBACK_VALUES",
    "Notifier",
    "AuditNotifier",
    "NotificationRecord",
    "TEMPLATES",
    "ResolutionStore",
    "InMemoryResolutionStore",
    "ResolutionSolver",
    "SolveOutcome",
    "PolicyOutcome",
]
