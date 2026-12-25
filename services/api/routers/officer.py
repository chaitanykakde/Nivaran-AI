"""Officer #INC queue, sensitive/#GRV tab, login, and Super Admin analytics."""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from guards.officer_auth import (
    OfficerPrincipal,
    authenticate,
    issue_token,
    require_officer,
    require_officer_write,
)

router = APIRouter(prefix="/api/officer", tags=["officer"])


class LoginRequest(BaseModel):
    username: str
    password: str


class ResolveRequest(BaseModel):
    resolution_text: str = Field(min_length=3)
    grievance_ids: list[str] = Field(default_factory=list)


class AssignRequest(BaseModel):
    officer_username: str | None = None


# ---- Resolution-layer request bodies ------------------------------------------
class DispatchRequest(BaseModel):
    action_type: str | None = None  # defaults to the playbook action for the category
    department_id: str | None = None
    notes: str | None = None
    due_days: int | None = None


class TaskStatusRequest(BaseModel):
    status: str = Field(pattern="^(pending|in_progress|done|blocked)$")
    notes: str | None = None


class RerouteDepartmentRequest(BaseModel):
    department_id: str = Field(min_length=2)
    reason: str | None = None


class PriorityRequest(BaseModel):
    priority: str = Field(pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")


class EvidenceRequest(BaseModel):
    note: str = Field(min_length=1)


class EscalateRequest(BaseModel):
    authority: str = Field(min_length=2)
    reason: str | None = None


class HumanCloseRequest(BaseModel):
    resolution_text: str = Field(min_length=3)


def _resolution_solver(conn):
    """Build a PgResolutionStore-backed solver bound to this live connection."""
    import sys
    from pathlib import Path

    worker_dir = Path(__file__).resolve().parents[2] / "resolution-worker"
    if str(worker_dir) not in sys.path:
        sys.path.insert(0, str(worker_dir))
    from pg_store import PgResolutionStore

    from nivaran_resolution.notifier import AuditNotifier
    from nivaran_resolution.solver import ResolutionSolver

    try:
        from nivaran_catalog.provider import CatalogProvider

        catalog = CatalogProvider()
    except Exception:
        catalog = None
    store = PgResolutionStore(conn)
    return ResolutionSolver(store, notifier=AuditNotifier(sink=store.record_notification), catalog=catalog), store


def _dsn(*, readonly: bool = False) -> str:
    if readonly:
        dsn = os.environ.get("SUPERADMIN_DATABASE_URL") or os.environ.get("DATABASE_URL")
    else:
        dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise HTTPException(status_code=503, detail="DATABASE_URL required")
    return dsn.replace("postgresql+psycopg://", "postgresql://")


def _connect(*, readonly: bool = False):
    import psycopg
    from psycopg.rows import dict_row

    kwargs = {"row_factory": dict_row, "connect_timeout": 5}
    if os.environ.get("PGBOUNCER", "0") == "1":
        kwargs["prepare_threshold"] = None
    try:
        conn = psycopg.connect(_dsn(readonly=readonly), **kwargs)
        if readonly:
            conn.execute("SET default_transaction_read_only = on")
        return conn
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc


def _scope_sql(principal: OfficerPrincipal) -> tuple[str, list[Any]]:
    clauses = ["g.is_historical = FALSE"]
    params: list[Any] = []
    if not principal.is_super_admin:
        if principal.department_id:
            clauses.append("g.responsible_department_id = %s")
            params.append(principal.department_id)
        if principal.taluka_scope:
            clauses.append("g.taluka_id = %s")
            params.append(principal.taluka_scope)
        if not principal.can_view_sensitive:
            clauses.append("g.sensitive = FALSE AND g.identity_hiding = FALSE")
    return " AND ".join(clauses), params


@router.post("/login")
def login(req: LoginRequest) -> dict:
    principal = authenticate(req.username, req.password)
    return {
        "token": issue_token(principal),
        "role": principal.role,
        "department_id": principal.department_id,
        "taluka_scope": principal.taluka_scope,
        "username": principal.username,
    }


@router.get("/incidents")
def incident_queue(principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    where, params = _scope_sql(principal)
    sql = f"""
        SELECT i.incident_code, i.status, i.category_id, i.department_id, i.taluka_id,
               i.member_count, i.sla_deadline, i.is_private_isolated,
               g.grievance_id, g.status AS grievance_status, g.sla_due_at, g.routing_lane,
               g.routing_reason_code, g.sensitive, g.identity_hiding, g.dispute_count,
               g.assigned_officer, g.context_health
        FROM incidents i
        JOIN grievances g ON g.incident_id = i.incident_id
        WHERE {where}
          AND g.status NOT IN ('RESOLVED', 'CLOSED')
          AND g.identity_hiding = FALSE
          AND g.status NOT IN ('DISPUTED', 'REOPENED')
        ORDER BY i.sla_deadline ASC, g.grievance_id ASC
    """
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    grouped: dict[str, dict] = {}
    for row in rows:
        bucket = grouped.setdefault(
            row["incident_code"],
            {
                "incident_code": row["incident_code"],
                "status": row["status"],
                "category_id": row["category_id"],
                "department_id": row["department_id"],
                "taluka_id": row["taluka_id"],
                "member_count": row["member_count"],
                "sla_deadline": row["sla_deadline"].isoformat() if row["sla_deadline"] else None,
                "grievances": [],
            },
        )
        bucket["grievances"].append(
            {
                "grievance_id": row["grievance_id"],
                "receipt_id": row["grievance_id"],
                "status": row["grievance_status"],
                "routing_lane": row["routing_lane"],
                "reason_code": row["routing_reason_code"],
                "dispute_count": row["dispute_count"],
                "sla_due_at": row["sla_due_at"].isoformat() if row["sla_due_at"] else None,
                "assigned_officer": row["assigned_officer"],
                "context_health": row["context_health"],
                "locked": row["grievance_status"] in ("DISPUTED", "REOPENED"),
            }
        )
    return {"incidents": list(grouped.values())}


@router.get("/direct-grievances")
def direct_queue(principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    where, params = _scope_sql(principal)
    sql = f"""
        SELECT g.grievance_id, g.status, g.category_id, g.responsible_department_id,
               g.taluka_id, g.sensitive, g.identity_hiding, g.dispute_count, g.routing_lane,
               g.routing_reason_code, g.anon_relay_token, g.sla_due_at, g.assigned_officer,
               g.context_health
        FROM grievances g
        WHERE {where}
          AND g.status NOT IN ('RESOLVED', 'CLOSED')
          AND (
                g.identity_hiding = TRUE
             OR g.sensitive = TRUE
             OR g.status IN ('DISPUTED', 'REOPENED')
             OR g.routing_lane = 'HUMAN_QUEUE'
          )
        ORDER BY g.sla_due_at ASC NULLS LAST
    """
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        if item.get("sla_due_at"):
            item["sla_due_at"] = item["sla_due_at"].isoformat()
        item["receipt_id"] = item["grievance_id"]
        item["reason_code"] = item.get("routing_reason_code")
        item["locked"] = item.get("status") in ("DISPUTED", "REOPENED")
        if item.get("identity_hiding"):
            item["anon_relay_token"] = item.get("anon_relay_token")
        out.append(item)
    return {"grievances": out}


@router.post("/grievances/{grievance_id}/resolve")
def resolve_one(
    grievance_id: str,
    req: ResolveRequest,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s AND is_historical = FALSE",
            (grievance_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="grievance not found")
        if principal.department_id and row["responsible_department_id"] != principal.department_id:
            raise HTTPException(status_code=403, detail="outside department scope")
        if row["status"] in ("DISPUTED", "REOPENED"):
            raise HTTPException(status_code=409, detail="disputed tickets cannot be bulk-closed")
        conn.execute(
            """
            UPDATE grievances
            SET status = 'RESOLVED', resolution_text = %s, resolved_at = NOW(), updated_at = NOW()
            WHERE grievance_id = %s
            """,
            (req.resolution_text, grievance_id),
        )
        conn.execute(
            """
            INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
            VALUES (%s, 'REEMBED_RESOLVED', 'GRIEVANCE', %s, %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (
                f"reembed:{grievance_id}:{req.resolution_text.strip()[:80]}",
                grievance_id,
                '{"reason":"officer_resolved"}',
            ),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
            VALUES (%s, 'HUMAN_OFFICER', %s, 'officer.resolve', %s, 'OFFICER_RESOLVE', '{}'::jsonb)
            """,
            (principal.username, principal.user_id, grievance_id),
        )
        conn.commit()
    return {"grievance_id": grievance_id, "status": "RESOLVED"}


@router.post("/incidents/{incident_code}/close")
def close_incident(
    incident_code: str,
    req: ResolveRequest,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    skipped: list[str] = []
    closed: list[str] = []
    with _connect() as conn:
        members = conn.execute(
            """
            SELECT g.grievance_id, g.status, g.sensitive, g.identity_hiding, g.responsible_department_id
            FROM grievances g
            JOIN incidents i ON i.incident_id = g.incident_id
            WHERE i.incident_code = %s AND g.is_historical = FALSE
            """,
            (incident_code,),
        ).fetchall()
        if not members:
            raise HTTPException(status_code=404, detail="incident not found")
        for row in members:
            if principal.department_id and row["responsible_department_id"] != principal.department_id:
                skipped.append(row["grievance_id"])
                continue
            if row["status"] in ("DISPUTED", "REOPENED") or row["sensitive"] or row["identity_hiding"]:
                skipped.append(row["grievance_id"])
                continue
            if req.grievance_ids and row["grievance_id"] not in req.grievance_ids:
                continue
            conn.execute(
                """
                UPDATE grievances
                SET status = 'RESOLVED', resolution_text = %s, resolved_at = NOW(), updated_at = NOW()
                WHERE grievance_id = %s
                """,
                (req.resolution_text, row["grievance_id"]),
            )
            closed.append(row["grievance_id"])
            conn.execute(
                """
                INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
                VALUES (%s, 'REEMBED_RESOLVED', 'GRIEVANCE', %s, %s::jsonb)
                ON CONFLICT (idempotency_key) DO NOTHING
                """,
                (
                    f"reembed:{row['grievance_id']}:{req.resolution_text.strip()[:80]}",
                    row["grievance_id"],
                    '{"reason":"incident_close"}',
                ),
            )
        remaining = conn.execute(
            """
            SELECT COUNT(*) AS n FROM grievances g
            JOIN incidents i ON i.incident_id = g.incident_id
            WHERE i.incident_code = %s AND g.status NOT IN ('RESOLVED', 'CLOSED')
            """,
            (incident_code,),
        ).fetchone()["n"]
        if remaining == 0:
            conn.execute(
                "UPDATE incidents SET status = 'RESOLVED', resolved_at = NOW(), updated_at = NOW() WHERE incident_code = %s",
                (incident_code,),
            )
        elif closed:
            conn.execute(
                "UPDATE incidents SET status = 'PARTIALLY_RESOLVED', updated_at = NOW() WHERE incident_code = %s",
                (incident_code,),
            )
        conn.commit()
    return {"incident_code": incident_code, "closed": closed, "skipped": skipped}


@router.get("/analytics")
def analytics(principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    if not principal.is_super_admin and principal.username != "shared-officer":
        # Officers may see their own department slice; super admin sees district-wide.
        pass
    where, params = _scope_sql(principal)
    with _connect(readonly=principal.is_super_admin) as conn:
        by_dept = conn.execute(
            f"""
            SELECT g.responsible_department_id AS department_id, COUNT(*) AS n,
                   SUM(CASE WHEN g.sla_breached THEN 1 ELSE 0 END) AS sla_breaches,
                   SUM(CASE WHEN g.status IN ('DISPUTED','REOPENED') THEN 1 ELSE 0 END) AS disputes
            FROM grievances g
            WHERE {where}
            GROUP BY g.responsible_department_id
            ORDER BY g.responsible_department_id
            """,
            params,
        ).fetchall()
        by_taluka = conn.execute(
            f"""
            SELECT g.taluka_id, COUNT(*) AS n
            FROM grievances g
            WHERE {where}
            GROUP BY g.taluka_id
            ORDER BY g.taluka_id
            """,
            params,
        ).fetchall()
        spike_row = conn.execute(
            "SELECT COUNT(*) AS n FROM incident_links WHERE link_type = 'POST_CLOSURE_SPIKE'"
        ).fetchone()
        spikes = spike_row["n"] if isinstance(spike_row, dict) else spike_row[0]
        dept_taluka = conn.execute(
            f"""
            SELECT g.responsible_department_id AS department_id, g.taluka_id, COUNT(*) AS n,
                   SUM(CASE WHEN g.sla_breached THEN 1 ELSE 0 END) AS sla_breaches
            FROM grievances g
            WHERE {where}
            GROUP BY g.responsible_department_id, g.taluka_id
            ORDER BY g.responsible_department_id, g.taluka_id
            """,
            params,
        ).fetchall()
        vol = conn.execute(
            f"""
            SELECT COUNT(*) AS grievances,
                   COUNT(DISTINCT g.incident_id) AS incidents,
                   SUM(CASE WHEN g.context_health = 'DEGRADED_VECTOR' THEN 1 ELSE 0 END) AS degraded_vector,
                   SUM(CASE WHEN g.sla_breached THEN 1 ELSE 0 END) AS sla_breaches
            FROM grievances g
            WHERE {where}
            """,
            params,
        ).fetchone()
        escalations = conn.execute(
            f"""
            SELECT COALESCE(g.routing_reason_code, 'UNROUTED') AS reason_code, COUNT(*) AS n
            FROM grievances g
            WHERE {where}
            GROUP BY COALESCE(g.routing_reason_code, 'UNROUTED')
            ORDER BY n DESC
            """,
            params,
        ).fetchall()
        queue_health = conn.execute(
            """
            SELECT status, COUNT(*) AS n
            FROM outbox_events
            GROUP BY status
            ORDER BY status
            """
        ).fetchall()
    return {
        "read_only": principal.is_super_admin,
        "by_department": [dict(r) for r in by_dept],
        "by_taluka": [dict(r) for r in by_taluka],
        "dept_taluka": [dict(r) for r in dept_taluka],
        "volume": dict(vol) if vol else {},
        "escalations": [dict(r) for r in escalations],
        "queue_health": [dict(r) for r in queue_health],
        "post_closure_spikes": spikes,
    }


def _scope_grievance(principal: OfficerPrincipal, row: dict) -> None:
    if principal.is_super_admin:
        return
    if principal.department_id and row.get("responsible_department_id") != principal.department_id:
        raise HTTPException(status_code=403, detail="outside department scope")
    if principal.taluka_scope and row.get("taluka_id") != principal.taluka_scope:
        raise HTTPException(status_code=403, detail="outside taluka scope")
    if not principal.can_view_sensitive and (row.get("sensitive") or row.get("identity_hiding")):
        raise HTTPException(status_code=403, detail="sensitive ticket hidden")


@router.get("/grievances/{grievance_id}")
def case_detail(grievance_id: str, principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    with _connect(readonly=principal.is_super_admin) as conn:
        row = conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s AND is_historical = FALSE",
            (grievance_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="grievance not found")
        record = dict(row)
        _scope_grievance(principal, record)
        precedent_ids = list(record.get("precedent_ids") or [])
        precedents = []
        if precedent_ids:
            precedents = conn.execute(
                """
                SELECT grievance_id, category_id, status, resolution_text, complaint_text,
                       sensitive, identity_hiding
                FROM grievances
                WHERE grievance_id = ANY(%s)
                """,
                (precedent_ids,),
            ).fetchall()
        audit = conn.execute(
            """
            SELECT actor, actor_type, action, reason_code, metadata, created_at
            FROM audit_logs
            WHERE grievance_id = %s
            ORDER BY created_at ASC
            """,
            (grievance_id,),
        ).fetchall()
        links = []
        if record.get("incident_id"):
            links = conn.execute(
                """
                SELECT l.link_type, l.confidence_score, l.reason_code,
                       src.incident_code AS src_incident_code,
                       dst.incident_code AS dst_incident_code
                FROM incident_links l
                JOIN incidents src ON src.incident_id = l.src_incident_id
                JOIN incidents dst ON dst.incident_id = l.dst_incident_id
                WHERE l.src_incident_id = %s OR l.dst_incident_id = %s
                ORDER BY l.created_at
                """,
                (record["incident_id"], record["incident_id"]),
            ).fetchall()
        draft_note = None
        for entry in reversed(list(audit)):
            meta = entry["metadata"] if isinstance(entry, dict) else None
            if isinstance(meta, str):
                import json
                meta = json.loads(meta)
            if isinstance(meta, dict) and meta.get("draft_note"):
                draft_note = meta.get("draft_note")
                break
    safe_precedents = []
    for p in precedents:
        item = dict(p)
        if item.get("status") not in {"RESOLVED", "CLOSED"} or item.get("sensitive") or item.get("identity_hiding"):
            continue
        safe_precedents.append(
            {
                "grievance_id": item["grievance_id"],
                "category_id": item["category_id"],
                "resolution_text": item.get("resolution_text"),
                "complaint_text": item.get("complaint_text"),
            }
        )
    return {
        "grievance_id": record["grievance_id"],
        "receipt_id": record["grievance_id"],
        "status": record["status"],
        "category_id": record["category_id"],
        "department_id": record["responsible_department_id"],
        "taluka_id": record.get("taluka_id"),
        "complaint_text": record.get("complaint_text") or record.get("scrubbed_summary"),
        "scrubbed_text": record.get("complaint_text") or record.get("scrubbed_summary"),
        "resolution_text": record.get("resolution_text"),
        "routing_lane": record.get("routing_lane"),
        "reason_code": record.get("routing_reason_code"),
        "routing_reason_code": record.get("routing_reason_code"),
        "context_health": record.get("context_health"),
        "detected_language": record.get("detected_language") or record.get("language_code"),
        "intake_confidence": record.get("intake_confidence"),
        "location_confidence": record.get("location_confidence"),
        "embedding_version": record.get("embedding_version"),
        "precedent_ids": list(record.get("precedent_ids") or []),
        "precedent_scores": record.get("precedent_scores") or [],
        "best_active_cosine": record.get("best_active_cosine"),
        "cluster_decision": record.get("cluster_decision"),
        "threshold_used": record.get("threshold_used"),
        "candidate_incident_id": record.get("candidate_incident_id"),
        "is_compound": record.get("is_compound"),
        "secondary_category_ids": list(record.get("secondary_category_ids") or []),
        "needs_location_triage": record.get("needs_location_triage"),
        "intent": (record.get("ext_metadata") or {}).get("intent") if isinstance(record.get("ext_metadata"), dict) else None,
        "fallback_reason": (record.get("ext_metadata") or {}).get("fallback_reason") if isinstance(record.get("ext_metadata"), dict) else None,
        "agent_tools": (record.get("ext_metadata") or {}).get("agent_tools") if isinstance(record.get("ext_metadata"), dict) else None,
        "sensitive": record.get("sensitive"),
        "identity_hiding": record.get("identity_hiding"),
        "anon_relay_token": record.get("anon_relay_token") if record.get("identity_hiding") else None,
        "assigned_officer": record.get("assigned_officer"),
        "sla_due_at": record["sla_due_at"].isoformat() if record.get("sla_due_at") else None,
        "locked": record["status"] in ("DISPUTED", "REOPENED"),
        "precedents": safe_precedents,
        "rag_badge": record.get("context_health") if record.get("context_health") in {"NOVEL_CASE", "DEGRADED_VECTOR"} else None,
        "draft_note": draft_note if record.get("routing_lane") == "AI_LANE" else None,
        "audit": [
            {
                "actor": a["actor"],
                "actor_type": a["actor_type"],
                "action": a["action"],
                "reason_code": a["reason_code"],
                "created_at": a["created_at"].isoformat() if a.get("created_at") else None,
            }
            for a in audit
        ],
        "incident_links": [dict(l) for l in links],
    }


@router.post("/grievances/{grievance_id}/assign")
def assign_one(
    grievance_id: str,
    req: AssignRequest,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    officer = req.officer_username or principal.username
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s AND is_historical = FALSE",
            (grievance_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="grievance not found")
        record = dict(row)
        _scope_grievance(principal, record)
        conn.execute(
            "UPDATE grievances SET assigned_officer = %s, updated_at = NOW() WHERE grievance_id = %s",
            (officer, grievance_id),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
            VALUES (%s, 'HUMAN_OFFICER', %s, 'officer.assign', %s, 'OFFICER_ASSIGN', '{}'::jsonb)
            """,
            (principal.username, principal.user_id, grievance_id),
        )
        conn.commit()
    return {"grievance_id": grievance_id, "assigned_officer": officer}


@router.post("/grievances/{grievance_id}/reopen")
def reopen_one(
    grievance_id: str,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s AND is_historical = FALSE",
            (grievance_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="grievance not found")
        record = dict(row)
        _scope_grievance(principal, record)
        if record["status"] != "DISPUTED":
            raise HTTPException(status_code=409, detail="Only DISPUTED grievances can be reopened")
        conn.execute(
            """
            UPDATE grievances
            SET status = 'IN_REVIEW', routing_lane = 'HUMAN_QUEUE',
                routing_reason_code = 'DISPUTE_REOPEN', updated_at = NOW()
            WHERE grievance_id = %s
            """,
            (grievance_id,),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
            VALUES (%s, 'HUMAN_OFFICER', %s, 'officer.reopen', %s, 'DISPUTE_REOPEN', '{}'::jsonb)
            """,
            (principal.username, principal.user_id, grievance_id),
        )
        conn.commit()
    return {"grievance_id": grievance_id, "status": "IN_REVIEW"}


@router.post("/analytics")
@router.patch("/analytics")
@router.delete("/analytics")
def analytics_write(principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    require_officer_write(principal)
    raise HTTPException(status_code=405, detail="analytics is read-only")


# ============================ Resolution layer (human tools) ===================
def _load_scoped_grievance(conn, principal: OfficerPrincipal, grievance_id: str) -> dict:
    row = conn.execute(
        "SELECT * FROM grievances WHERE grievance_id = %s AND is_historical = FALSE",
        (grievance_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="grievance not found")
    record = dict(row)
    _scope_grievance(principal, record)
    return record


@router.get("/grievances/{grievance_id}/tasks")
def list_tasks(grievance_id: str, principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    """view department tasks + their status for a grievance (get_task_status)."""
    with _connect(readonly=principal.is_super_admin) as conn:
        _load_scoped_grievance(conn, principal, grievance_id)
        rows = conn.execute(
            """
            SELECT task_id, department_id, action_type, status, assigned_officer,
                   due_at, notes, created_at, updated_at
            FROM department_tasks WHERE grievance_id = %s ORDER BY created_at ASC
            """,
            (grievance_id,),
        ).fetchall()
    tasks = []
    for r in rows:
        item = dict(r)
        for k in ("due_at", "created_at", "updated_at"):
            if item.get(k):
                item[k] = item[k].isoformat()
        item["task_id"] = str(item["task_id"])
        tasks.append(item)
    return {"grievance_id": grievance_id, "tasks": tasks}


@router.post("/grievances/{grievance_id}/dispatch")
def dispatch_field_team(
    grievance_id: str, req: DispatchRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """dispatch_field_team: create/record a department work order (task)."""
    require_officer_write(principal)
    from datetime import datetime, timedelta, timezone

    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        solver, store = _resolution_solver(conn)
        entry = solver.get_resolution_playbook(record.get("category_id"))
        action_type = req.action_type or (entry.action_type if entry else "inspection")
        department_id = req.department_id or record.get("responsible_department_id") or (
            entry.department_id if entry else "D020"
        )
        due_days = req.due_days or (entry.default_sla_days if entry else 5)
        due_at = datetime.now(timezone.utc) + timedelta(days=max(1, int(due_days)))
        task = solver.create_department_task(
            grievance_id,
            department_id=department_id,
            action_type=action_type,
            due_at=due_at,
            notes=req.notes,
        )
        store.write_audit_log(
            "officer.dispatch_field_team",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="FIELD_DISPATCH",
            metadata={"task_id": task.task_id, "department_id": department_id},
        )
        conn.commit()
    return {"grievance_id": grievance_id, "task_id": task.task_id, "status": task.status,
            "action_type": action_type, "department_id": department_id}


@router.post("/tasks/{task_id}/status")
def set_task_status(
    task_id: str, req: TaskStatusRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """Department officer transitions a task. status=done triggers the AI
    confirmation step (request_citizen_confirmation / human-close for locked)."""
    require_officer_write(principal)
    with _connect() as conn:
        solver, store = _resolution_solver(conn)
        task = store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        record = _load_scoped_grievance(conn, principal, task.grievance_id)
        try:
            store.set_task_status(task_id, req.status, actor=principal.username, notes=req.notes)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        store.write_audit_log(
            "officer.task_status",
            grievance_id=task.grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code=f"TASK_{req.status.upper()}",
            metadata={"task_id": task_id, "status": req.status},
        )
        notified = None
        if req.status == "done":
            notified = solver.on_task_done(task.grievance_id, task_id)
        conn.commit()
    return {"task_id": task_id, "grievance_id": task.grievance_id, "status": req.status,
            "confirmation_notified": notified}


@router.post("/grievances/{grievance_id}/reroute-department")
def reroute_department(
    grievance_id: str, req: RerouteDepartmentRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """assign_department / reroute_department: set responsible_department_id + audit."""
    require_officer_write(principal)
    with _connect() as conn:
        _load_scoped_grievance(conn, principal, grievance_id)
        conn.execute(
            "UPDATE grievances SET responsible_department_id = %s, updated_at = NOW() WHERE grievance_id = %s",
            (req.department_id, grievance_id),
        )
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.reroute_department",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="DEPT_REROUTE",
            metadata={"department_id": req.department_id, "reason": req.reason},
        )
        conn.commit()
    return {"grievance_id": grievance_id, "responsible_department_id": req.department_id}


@router.post("/grievances/{grievance_id}/protected-review")
def start_protected_review(
    grievance_id: str, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """start_protected_review: open the human-only protected flow for a locked case."""
    require_officer_write(principal)
    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        if not (record.get("sensitive") or record.get("identity_hiding")):
            raise HTTPException(status_code=409, detail="grievance is not a protected/locked case")
        conn.execute(
            """
            UPDATE grievances SET status = 'IN_REVIEW', routing_lane = 'HUMAN_QUEUE',
                   human_review = TRUE, solver_path = 'HUMAN', updated_at = NOW()
            WHERE grievance_id = %s
            """,
            (grievance_id,),
        )
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.protected_review",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="PROTECTED_REVIEW",
        )
        conn.commit()
    return {"grievance_id": grievance_id, "status": "IN_REVIEW"}


@router.get("/grievances/{grievance_id}/masked-contact")
def masked_citizen_contact(
    grievance_id: str, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """masked_citizen_contact: return ONLY the ANON relay alias, never raw PII."""
    with _connect(readonly=principal.is_super_admin) as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
    return {
        "grievance_id": grievance_id,
        "privacy_mode": record.get("privacy_mode"),
        "anon_relay_token": record.get("anon_relay_token"),
        "contact": record.get("anon_relay_token") or "ANON-UNASSIGNED",
    }


@router.post("/grievances/{grievance_id}/request-evidence")
def request_evidence(
    grievance_id: str, req: EvidenceRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """request_evidence: record an evidence request (audit only; no PII stored)."""
    require_officer_write(principal)
    with _connect() as conn:
        _load_scoped_grievance(conn, principal, grievance_id)
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.request_evidence",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="EVIDENCE_REQUEST",
            metadata={"note": req.note[:500]},
        )
        conn.commit()
    return {"grievance_id": grievance_id, "requested": True}


@router.post("/grievances/{grievance_id}/priority")
def change_priority(
    grievance_id: str, req: PriorityRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """change_priority: set the grievance priority + audit."""
    require_officer_write(principal)
    with _connect() as conn:
        _load_scoped_grievance(conn, principal, grievance_id)
        conn.execute(
            "UPDATE grievances SET priority = %s, updated_at = NOW() WHERE grievance_id = %s",
            (req.priority, grievance_id),
        )
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.change_priority",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="PRIORITY_CHANGE",
            metadata={"priority": req.priority},
        )
        conn.commit()
    return {"grievance_id": grievance_id, "priority": req.priority}


@router.post("/grievances/{grievance_id}/escalate")
def escalate_to_authority(
    grievance_id: str, req: EscalateRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """escalate_to_authority: record an escalation + audit."""
    require_officer_write(principal)
    with _connect() as conn:
        _load_scoped_grievance(conn, principal, grievance_id)
        conn.execute(
            """
            UPDATE grievances SET routing_lane = 'HUMAN_QUEUE', human_review = TRUE,
                   routing_reason_code = 'ESCALATED', updated_at = NOW()
            WHERE grievance_id = %s
            """,
            (grievance_id,),
        )
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.escalate_to_authority",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="ESCALATED",
            metadata={"authority": req.authority, "reason": req.reason},
        )
        conn.commit()
    return {"grievance_id": grievance_id, "escalated_to": req.authority}


@router.post("/grievances/{grievance_id}/close")
def human_close(
    grievance_id: str, req: HumanCloseRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """write_resolution + close_ticket (human). Records resolution_text and
    resolution_actor=HUMAN_OFFICER. The only close path for locked cases."""
    require_officer_write(principal)
    with _connect() as conn:
        _load_scoped_grievance(conn, principal, grievance_id)
        solver, _ = _resolution_solver(conn)
        result = solver.close_ticket(
            grievance_id,
            actor="HUMAN_OFFICER",
            ai_auto_closed=False,
            resolution_text=req.resolution_text,
        )
        conn.commit()
    return {"grievance_id": grievance_id, "status": result.get("status"),
            "resolution_actor": result.get("resolution_actor")}
