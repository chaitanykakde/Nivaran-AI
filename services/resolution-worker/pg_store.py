"""Postgres-backed ResolutionStore (psycopg). Mirrors InMemoryResolutionStore.

Lives next to the worker; imported by both the resolution worker and the API
officer endpoints. Connection handling matches services/api/routers/officer.py
(fail-closed, PgBouncer-aware). All writes go through the caller's transaction.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
for _extra in (_ROOT / "packages" / "resolution", _ROOT / "packages" / "catalog", _ROOT / "packages" / "db"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from nivaran_resolution.store import ResolutionStore  # noqa: E402
from nivaran_resolution.tasks import (  # noqa: E402
    DepartmentTask,
    TASK_PENDING,
    can_transition,
)

_GRIEVANCE_FIELDS = {
    "status",
    "routing_lane",
    "routing_reason_code",
    "solver_path",
    "human_review",
    "ai_auto_closed",
    "resolution_actor",
    "citizen_feedback",
    "department_task_id",
    "resolution_text",
    "incident_id",
    "sla_due_at",
    "sla_breached",
    "resolved_at",
    "responsible_department_id",
    "priority",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _row_to_task(row: dict[str, Any]) -> DepartmentTask:
    return DepartmentTask(
        task_id=str(row["task_id"]),
        grievance_id=row["grievance_id"],
        department_id=row["department_id"],
        action_type=row["action_type"],
        status=row["status"],
        assigned_officer=row.get("assigned_officer"),
        due_at=row.get("due_at"),
        notes=row.get("notes"),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )


class PgResolutionStore(ResolutionStore):
    """One instance wraps a single live psycopg connection (caller owns the txn)."""

    def __init__(self, conn) -> None:
        self._conn = conn

    # ---- grievance ------------------------------------------------------------
    def get_grievance(self, grievance_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s",
            (grievance_id,),
        ).fetchone()
        return dict(row) if row else None

    def update_grievance(self, grievance_id: str, **fields: Any) -> None:
        cols = [k for k in fields if k in _GRIEVANCE_FIELDS]
        if not cols:
            return
        assignments = ", ".join(f"{c} = %s" for c in cols) + ", updated_at = NOW()"
        params = [fields[c] for c in cols] + [grievance_id]
        self._conn.execute(
            f"UPDATE grievances SET {assignments} WHERE grievance_id = %s",
            params,
        )

    # ---- department tasks -----------------------------------------------------
    def create_department_task(self, task: DepartmentTask) -> DepartmentTask:
        row = self._conn.execute(
            """
            INSERT INTO department_tasks
                (grievance_id, department_id, action_type, status, assigned_officer, due_at, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING task_id, grievance_id, department_id, action_type, status,
                      assigned_officer, due_at, notes, created_at, updated_at
            """,
            (
                task.grievance_id,
                task.department_id,
                task.action_type,
                task.status or TASK_PENDING,
                task.assigned_officer,
                task.due_at,
                task.notes,
            ),
        ).fetchone()
        return _row_to_task(dict(row))

    def get_task(self, task_id: str) -> DepartmentTask | None:
        row = self._conn.execute(
            "SELECT * FROM department_tasks WHERE task_id = %s", (task_id,)
        ).fetchone()
        return _row_to_task(dict(row)) if row else None

    def get_task_for_grievance(self, grievance_id: str) -> DepartmentTask | None:
        row = self._conn.execute(
            """
            SELECT * FROM department_tasks
            WHERE grievance_id = %s ORDER BY created_at DESC LIMIT 1
            """,
            (grievance_id,),
        ).fetchone()
        return _row_to_task(dict(row)) if row else None

    def set_task_status(
        self, task_id: str, status: str, *, actor: str | None = None, notes: str | None = None
    ) -> DepartmentTask:
        current = self.get_task(task_id)
        if current is None:
            raise KeyError(task_id)
        if status != current.status and not can_transition(current.status, status):
            raise ValueError(f"illegal task transition {current.status} -> {status}")
        row = self._conn.execute(
            """
            UPDATE department_tasks
            SET status = %s,
                assigned_officer = COALESCE(%s, assigned_officer),
                notes = COALESCE(%s, notes),
                updated_at = NOW()
            WHERE task_id = %s
            RETURNING *
            """,
            (status, actor, notes, task_id),
        ).fetchone()
        return _row_to_task(dict(row))

    # ---- clustering / precedents ----------------------------------------------
    def search_open_duplicates(self, grievance_id: str) -> list[str]:
        base = self._conn.execute(
            "SELECT incident_id, duplicate_cluster_id FROM grievances WHERE grievance_id = %s",
            (grievance_id,),
        ).fetchone()
        if not base:
            return []
        base = dict(base)
        incident_id = base.get("incident_id")
        cluster = base.get("duplicate_cluster_id")
        if not incident_id and not cluster:
            return []
        rows = self._conn.execute(
            """
            SELECT grievance_id FROM grievances
            WHERE grievance_id <> %s
              AND status NOT IN ('RESOLVED', 'CLOSED')
              AND (
                    (%s::uuid IS NOT NULL AND incident_id = %s::uuid)
                 OR (%s::text IS NOT NULL AND duplicate_cluster_id = %s::text)
              )
            ORDER BY grievance_id
            """,
            (grievance_id, incident_id, incident_id, cluster, cluster),
        ).fetchall()
        return [r["grievance_id"] if isinstance(r, dict) else r[0] for r in rows]

    def search_precedents(self, grievance_id: str) -> list[str]:
        row = self._conn.execute(
            "SELECT precedent_ids FROM grievances WHERE grievance_id = %s",
            (grievance_id,),
        ).fetchone()
        if not row:
            return []
        row = dict(row)
        return list(row.get("precedent_ids") or [])

    def fetch_precedent_details(self, grievance_id: str) -> list[dict[str, Any]]:
        pids = self.search_precedents(grievance_id)
        if not pids:
            return []
        rows = self._conn.execute(
            """
            SELECT grievance_id, taluka_id, resolution_text, complaint_text
            FROM grievances
            WHERE grievance_id = ANY(%s)
              AND COALESCE(sensitive, FALSE) = FALSE
              AND COALESCE(identity_hiding, FALSE) = FALSE
              AND COALESCE(precedent_excluded, FALSE) = FALSE
            """,
            (pids,),
        ).fetchall()
        by_id = {dict(r)["grievance_id"]: dict(r) for r in rows}
        return [by_id[p] for p in pids if p in by_id]

    def dispatch_department_outbox(
        self, grievance_id: str, department_id: str, payload: dict[str, Any]
    ) -> str | None:
        import json

        key = f"dept-dispatch:{grievance_id}:{department_id}:{payload.get('task_id') or 'auto'}"
        self._conn.execute(
            """
            INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
            VALUES (%s, 'DEPT_DISPATCH', 'GRIEVANCE', %s, %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (key, grievance_id, json.dumps(payload, default=str)),
        )
        return key

    # ---- audit ----------------------------------------------------------------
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
        import json

        self._conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            """,
            (
                actor,
                actor_type,
                actor_id,
                action,
                grievance_id,
                reason_code,
                json.dumps(metadata or {}, default=str),
            ),
        )

    # ---- notification outbox (production AuditNotifier sink) ------------------
    def record_notification(self, record: Any) -> str | None:
        import json

        context = dict(getattr(record, "context", {}) or {})
        payload = {
            "template": record.template,
            "task_state": getattr(record, "task_state", None),
            "context": context,
        }
        self._conn.execute(
            """
            INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
            VALUES (%s, 'CITIZEN_NOTIFY', 'GRIEVANCE', %s, %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (record.idempotency_key, record.grievance_id, json.dumps(payload, default=str)),
        )
        return None


def connect(*, autocommit: bool = False):
    """Open a fail-closed psycopg connection (dict rows), matching officer.py."""
    import psycopg
    from psycopg.rows import dict_row

    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL required for resolution worker")
    kwargs: dict[str, Any] = {"row_factory": dict_row, "connect_timeout": 5, "autocommit": autocommit}
    if os.environ.get("PGBOUNCER", "0") == "1":
        kwargs["prepare_threshold"] = None
    return psycopg.connect(dsn.replace("postgresql+psycopg://", "postgresql://"), **kwargs)


__all__ = ["PgResolutionStore", "connect"]
