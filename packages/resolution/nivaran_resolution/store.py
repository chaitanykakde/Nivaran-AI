"""Resolution-layer persistence boundary.

The solver tools and loop depend ONLY on :class:`ResolutionStore`, never on a
database directly, so the whole loop is unit-testable offline with
:class:`InMemoryResolutionStore`. A Postgres-backed implementation lives in
``services/resolution-worker/pg_store.py`` and mirrors this interface exactly.

A "grievance view" is a plain dict with (at least) these keys:
    grievance_id, status, category_id, responsible_department_id, taluka_id,
    sensitive, identity_hiding, routing_lane, incident_id, duplicate_cluster_id,
    precedent_ids, anon_relay_token, solver_path, human_review, ai_auto_closed,
    resolution_actor, citizen_feedback, department_task_id, resolution_text.
Only a subset is required for any given tool; missing keys read as None.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any

from .tasks import (
    DepartmentTask,
    TASK_DONE,
    TASK_PENDING,
    can_transition,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ResolutionStore(ABC):
    # ---- grievance ------------------------------------------------------------
    @abstractmethod
    def get_grievance(self, grievance_id: str) -> dict[str, Any] | None: ...
    @abstractmethod
    def update_grievance(self, grievance_id: str, **fields: Any) -> None: ...

    # ---- department tasks -----------------------------------------------------
    @abstractmethod
    def create_department_task(self, task: DepartmentTask) -> DepartmentTask: ...
    @abstractmethod
    def get_task(self, task_id: str) -> DepartmentTask | None: ...
    @abstractmethod
    def get_task_for_grievance(self, grievance_id: str) -> DepartmentTask | None: ...
    @abstractmethod
    def set_task_status(
        self, task_id: str, status: str, *, actor: str | None = None, notes: str | None = None
    ) -> DepartmentTask: ...

    # ---- clustering / precedents (reuse Component 2/3 enrichment outputs) -----
    @abstractmethod
    def search_open_duplicates(self, grievance_id: str) -> list[str]: ...
    @abstractmethod
    def search_precedents(self, grievance_id: str) -> list[str]: ...

    # ---- audit ----------------------------------------------------------------
    @abstractmethod
    def write_audit_log(
        self,
        action: str,
        *,
        grievance_id: str | None = None,
        actor: str = "AI_SYSTEM",
        actor_type: str = "AI_SYSTEM",
        actor_id: str = "resolution-worker",
        reason_code: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None: ...

    # ---- notification outbox (used by the production AuditNotifier sink) ------
    def record_notification(self, record: Any) -> str | None:  # pragma: no cover - default no-op
        return None

    # ---- autonomous agent helpers (safe defaults for minimal stores) ----------
    def fetch_precedent_details(self, grievance_id: str) -> list[dict[str, Any]]:
        return [{"grievance_id": pid} for pid in self.search_precedents(grievance_id)]

    def dispatch_department_outbox(
        self, grievance_id: str, department_id: str, payload: dict[str, Any]
    ) -> str | None:
        return None


class InMemoryResolutionStore(ResolutionStore):
    """Offline store. Seed grievances with :meth:`seed_grievance`."""

    def __init__(self) -> None:
        self.grievances: dict[str, dict[str, Any]] = {}
        self.tasks: dict[str, DepartmentTask] = {}
        self.audit: list[dict[str, Any]] = []
        self.notifications: list[Any] = []
        self.dispatches: list[dict[str, Any]] = []
        self._seq = 0

    # test / seed helper
    def seed_grievance(self, grievance_id: str, **fields: Any) -> dict[str, Any]:
        row = {
            "grievance_id": grievance_id,
            "status": "SUBMITTED",
            "category_id": None,
            "responsible_department_id": None,
            "taluka_id": None,
            "sensitive": False,
            "identity_hiding": False,
            "routing_lane": None,
            "incident_id": None,
            "duplicate_cluster_id": None,
            "precedent_ids": [],
            "anon_relay_token": None,
            "solver_path": None,
            "human_review": False,
            "ai_auto_closed": False,
            "resolution_actor": None,
            "citizen_feedback": "NONE",
            "department_task_id": None,
            "resolution_text": None,
            "sla_due_at": None,
            "sla_breached": False,
        }
        row.update(fields)
        self.grievances[grievance_id] = row
        return row

    def get_grievance(self, grievance_id: str) -> dict[str, Any] | None:
        row = self.grievances.get(grievance_id)
        return dict(row) if row is not None else None

    def update_grievance(self, grievance_id: str, **fields: Any) -> None:
        row = self.grievances.get(grievance_id)
        if row is None:
            raise KeyError(grievance_id)
        row.update(fields)

    def create_department_task(self, task: DepartmentTask) -> DepartmentTask:
        if not task.task_id:
            self._seq += 1
            task.task_id = f"TASK-{self._seq:06d}"
        task.created_at = task.created_at or _now()
        task.updated_at = _now()
        task.status = task.status or TASK_PENDING
        self.tasks[task.task_id] = task
        return task

    def get_task(self, task_id: str) -> DepartmentTask | None:
        return self.tasks.get(task_id)

    def get_task_for_grievance(self, grievance_id: str) -> DepartmentTask | None:
        latest: DepartmentTask | None = None
        for task in self.tasks.values():
            if task.grievance_id == grievance_id:
                if latest is None or (task.created_at or _now()) >= (latest.created_at or _now()):
                    latest = task
        return latest

    def set_task_status(
        self, task_id: str, status: str, *, actor: str | None = None, notes: str | None = None
    ) -> DepartmentTask:
        task = self.tasks.get(task_id)
        if task is None:
            raise KeyError(task_id)
        if status != task.status and not can_transition(task.status, status):
            raise ValueError(f"illegal task transition {task.status} -> {status}")
        task.status = status
        if actor is not None:
            task.assigned_officer = actor
        if notes is not None:
            task.notes = notes
        task.updated_at = _now()
        return task

    def search_open_duplicates(self, grievance_id: str) -> list[str]:
        row = self.grievances.get(grievance_id)
        if row is None:
            return []
        cluster = row.get("duplicate_cluster_id") or row.get("incident_id")
        if not cluster:
            return []
        out: list[str] = []
        for gid, other in self.grievances.items():
            if gid == grievance_id:
                continue
            same_cluster = (
                other.get("duplicate_cluster_id") == cluster
                or other.get("incident_id") == cluster
            )
            if same_cluster and other.get("status") not in ("RESOLVED", "CLOSED"):
                out.append(gid)
        return sorted(out)

    def search_precedents(self, grievance_id: str) -> list[str]:
        row = self.grievances.get(grievance_id)
        if row is None:
            return []
        return list(row.get("precedent_ids") or [])

    def write_audit_log(
        self,
        action: str,
        *,
        grievance_id: str | None = None,
        actor: str = "AI_SYSTEM",
        actor_type: str = "AI_SYSTEM",
        actor_id: str = "resolution-worker",
        reason_code: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.audit.append(
            {
                "action": action,
                "grievance_id": grievance_id,
                "actor": actor,
                "actor_type": actor_type,
                "actor_id": actor_id,
                "reason_code": reason_code,
                "metadata": metadata or {},
                "created_at": _now(),
            }
        )

    def record_notification(self, record: Any) -> str | None:
        self.notifications.append(record)
        return None

    def fetch_precedent_details(self, grievance_id: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for pid in self.search_precedents(grievance_id):
            other = self.grievances.get(pid)
            out.append(
                {
                    "grievance_id": pid,
                    "taluka_id": other.get("taluka_id") if other else None,
                    "resolution_text": other.get("resolution_text") if other else None,
                    "complaint_text": other.get("complaint_text") if other else None,
                }
            )
        return out

    def dispatch_department_outbox(
        self, grievance_id: str, department_id: str, payload: dict[str, Any]
    ) -> str | None:
        key = f"dept-dispatch:{grievance_id}:{department_id}:{len(self.dispatches) + 1}"
        self.dispatches.append(
            {
                "idempotency_key": key,
                "grievance_id": grievance_id,
                "department_id": department_id,
                "payload": payload,
            }
        )
        return key

    # convenience for the solver's due-date computation
    @staticmethod
    def due_from_sla(days: int, *, start: datetime | None = None) -> datetime:
        return (start or _now()) + timedelta(days=max(1, int(days)))


__all__ = ["ResolutionStore", "InMemoryResolutionStore"]
