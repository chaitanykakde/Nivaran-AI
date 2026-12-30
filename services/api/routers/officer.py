"""Officer #INC queue, sensitive/#GRV tab, login, and Super Admin analytics."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import time
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from guards.officer_auth import (
    OfficerPrincipal,
    authenticate,
    issue_token,
    require_officer,
    require_officer_write,
    require_super_admin_write,
)
from domain.case_view import build_progress, explain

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
    action_type: str | None = Field(default=None, pattern="^(inspection|repair|verification|referral|review)$")
    department_id: str | None = None
    notes: str | None = None
    due_days: int | None = Field(default=None, ge=1, le=365)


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


class CaseEditRequest(BaseModel):
    """Corrections by the super admin. Only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid")

    complaint_text: str | None = Field(default=None, min_length=5, max_length=4000)
    category_id: str | None = Field(default=None, pattern=r"^C\d{3}$")
    taluka_id: str | None = Field(default=None, max_length=32)
    locality: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    nearby_landmark: str | None = Field(default=None, max_length=200)
    reason: str = Field(min_length=3, max_length=300)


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
            # Per transaction (BEGIN READ ONLY), never a session SET: PgBouncer
            # would hand the read-only session to the workers and stop their writes.
            conn.read_only = True
        return conn
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc


def _scope_sql(principal: OfficerPrincipal, *, include_historical: bool = False) -> tuple[str, list[Any]]:
    from domain.incident_desk import enabled

    clauses = ["TRUE" if include_historical else "g.is_historical = FALSE"]
    params: list[Any] = []
    if not principal.is_super_admin:
        if not principal.is_resolving_officer:
            clauses.append("(g.ext_metadata->>'department_assignment_pending') IS DISTINCT FROM 'true'")
        if principal.department_id:
            clauses.append("g.responsible_department_id = %s")
            params.append(principal.department_id)
        if principal.taluka_scope:
            clauses.append("g.taluka_id = %s")
            params.append(principal.taluka_scope)
    if enabled() or not principal.is_super_admin:
        if not principal.can_review_protected_cases:
            clauses.append("g.sensitive = FALSE AND g.identity_hiding = FALSE")
    return " AND ".join(clauses), params


def _finish_open_tasks(conn, grievance_id: str, actor: str) -> list[str]:
    """A resolved case has no outstanding work order: mark its open tasks done."""
    rows = conn.execute(
        """
        UPDATE department_tasks
        SET status = 'done', assigned_officer = COALESCE(assigned_officer, %s), updated_at = NOW()
        WHERE grievance_id = %s AND status IN ('pending', 'in_progress', 'blocked')
        RETURNING task_id
        """,
        (actor, grievance_id),
    ).fetchall()
    return [str(r["task_id"]) for r in rows]


def _refresh_incident(conn, incident_id: Any) -> None:
    """Keep the #INC status in step with its members after any close path."""
    if not incident_id:
        return
    conn.execute(
        """
        UPDATE incidents i
        SET status = CASE WHEN m.open_count = 0 THEN 'RESOLVED' ELSE 'PARTIALLY_RESOLVED' END,
            resolved_at = CASE WHEN m.open_count = 0 THEN COALESCE(i.resolved_at, NOW()) ELSE NULL END,
            updated_at = NOW()
        FROM (
            SELECT COUNT(*) FILTER (WHERE status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK')) AS open_count
            FROM grievances WHERE incident_id = %s
        ) m
        WHERE i.incident_id = %s
        """,
        (incident_id, incident_id),
    )


@router.post("/login")
def login(req: LoginRequest) -> dict:
    principal = authenticate(req.username, req.password)
    return {
        "token": issue_token(principal),
        "role": principal.role,
        "department_level": principal.department_level,
        "department_id": principal.department_id,
        "taluka_scope": principal.taluka_scope,
        "username": principal.username,
    }


@router.get("/incidents")
def incident_queue(
    principal: OfficerPrincipal = Depends(require_officer),
    q: str = Query("", max_length=100),
    lane: Literal["HUMAN_QUEUE", "AI_LANE"] | None = None,
    limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0),
    sort: Literal["newest", "deadline"] | None = None,
) -> dict:
    where, params = _scope_sql(principal)
    members = f"""
        SELECT i.incident_id, g.submitted_at, i.incident_code, i.status, i.category_id, i.department_id, i.taluka_id,
               i.member_count, i.sla_deadline, i.is_private_isolated,
               c.category AS category_name,t.taluka_name,d.department_name,
               g.grievance_id, g.status AS grievance_status, g.sla_due_at, g.routing_lane,
               g.routing_reason_code, g.sensitive, g.identity_hiding, g.dispute_count,
               g.assigned_officer, g.context_health,
               (SELECT COUNT(*) FROM grievance_attachments a WHERE a.grievance_id = g.grievance_id) AS attachment_count
        FROM incidents i
        JOIN grievances g ON g.incident_id = i.incident_id
        LEFT JOIN category_master c ON c.category_id=i.category_id
        LEFT JOIN talukas t ON t.taluka_id=i.taluka_id
        LEFT JOIN department_directory d ON d.department_id=i.department_id
        WHERE {where}
          AND g.status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK')
          AND g.sensitive = FALSE
          AND g.identity_hiding = FALSE
          AND i.is_private_isolated = FALSE
          AND g.status NOT IN ('DISPUTED', 'REOPENED')
    """
    with _connect() as conn:
        if limit is None:
            rows = conn.execute(members + " ORDER BY i.sla_deadline ASC, g.grievance_id ASC", params).fetchall()
            summary = {}
        else:
            grouped_sql = f"""WITH scoped AS ({members}), grouped AS (
                SELECT incident_id, incident_code, sla_deadline, max(submitted_at) AS latest,
                       COALESCE(NULLIF(max(member_count),0),count(*)) AS members,
                       bool_or(routing_lane='HUMAN_QUEUE') AS human,
                       bool_or(routing_lane='AI_LANE') AS ai,
                       bool_or(strpos(lower(concat_ws(' ',incident_code,grievance_id,category_id,
                           category_name,taluka_id,taluka_name,department_name)),%s)>0) AS matches
                FROM scoped GROUP BY incident_id,incident_code,sla_deadline
            )"""
            values = [*params, q.strip().lstrip("#").lower()]
            match = "matches"
            if lane:
                match += " AND " + ("human" if lane == "HUMAN_QUEUE" else "ai")
            summary = conn.execute(grouped_sql + f"""SELECT count(*) AS all,
                count(*) FILTER (WHERE human) AS human, count(*) FILTER (WHERE ai) AS ai,
                count(*) FILTER (WHERE {match}) AS total,
                COALESCE(sum(members) FILTER (WHERE {match}),0)::int AS total_members
                FROM grouped""", values).fetchone()
            order = "sla_deadline ASC NULLS LAST, latest DESC NULLS LAST, incident_code DESC" if sort == "deadline" else "latest DESC NULLS LAST, incident_code DESC"
            rows = conn.execute(grouped_sql + f""", page AS (
                SELECT *, row_number() OVER (ORDER BY {order}) AS position
                FROM grouped WHERE {match} ORDER BY {order} LIMIT %s OFFSET %s
            ) SELECT scoped.* FROM page JOIN scoped USING (incident_id)
            ORDER BY page.position,scoped.submitted_at DESC NULLS LAST,scoped.grievance_id DESC""",
                [*values, limit, offset],
            ).fetchall()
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
                "attachment_count": int(row.get("attachment_count") or 0),
                "locked": row["grievance_status"] in ("DISPUTED", "REOPENED"),
            }
        )
    return {"incidents": list(grouped.values()), **summary}


@router.get("/direct-grievances")
def direct_queue(
    include_ai: bool = Query(default=False),
    limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0),
    q: str = Query("", max_length=100), lane: str | None = None, status: str | None = None,
    category_id: str | None = None, taluka_id: str | None = None,
    sensitive: bool = False, identity: bool = False,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    """Human/protected queue. ``include_ai=true`` adds every open AI_LANE case."""
    where, params = _scope_sql(principal)
    ai_clause = "OR g.routing_lane = 'AI_LANE'" if include_ai else ""
    assignment_join = ""
    assignment_columns = "NULL AS work_order_id, NULL AS incident_code"
    if principal.role == "OFFICER" and principal.department_id:
        assignment_join = """
            LEFT JOIN LATERAL (
                SELECT w.id, i.incident_code, w.department_id
                FROM incident_work_orders w
                JOIN incidents i ON i.incident_id=w.incident_id AND i.work_round=w.work_round
                WHERE w.incident_id=g.incident_id AND w.department_id=%s
                  AND (%s::text IS NULL OR w.taluka_id=%s)
                  AND w.status<>'RETURNED' AND NOT w.is_redacted AND NOT i.is_private_isolated
                  AND NOT EXISTS (
                      SELECT 1 FROM grievances member
                      JOIN category_master category USING(category_id)
                      WHERE member.incident_id=i.incident_id AND NOT member.is_historical
                        AND (member.sensitive OR member.identity_hiding OR member.anon_relay_token IS NOT NULL
                             OR category.sensitive OR category.identity_hiding)
                  )
                ORDER BY w.created_at DESC,w.id DESC LIMIT 1
            ) assigned ON TRUE
        """
        assignment_columns = "assigned.id AS work_order_id, assigned.incident_code"
        where = f"({where} OR (NOT g.is_historical AND assigned.id IS NOT NULL))"
        params = [principal.department_id, principal.taluka_scope, principal.taluka_scope, *params]
    department = ("COALESCE(assigned.department_id,g.responsible_department_id)" if assignment_join
                  else "g.responsible_department_id")
    sql = f"""
        SELECT g.grievance_id, g.status, g.category_id, {department} AS responsible_department_id,
               {assignment_columns},
               g.taluka_id, g.sensitive, g.identity_hiding, g.dispute_count, g.routing_lane,
               g.routing_reason_code, g.anon_relay_token, g.submitted_at, g.sla_due_at, g.assigned_officer,
               g.context_health, g.priority, g.sla_breached,
               (SELECT COUNT(*) FROM grievance_attachments a WHERE a.grievance_id = g.grievance_id) AS attachment_count
        FROM grievances g
        {assignment_join}
        WHERE {where}
          AND g.status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK')
          AND (
                g.identity_hiding = TRUE
             OR g.sensitive = TRUE
             OR g.status IN ('DISPUTED', 'REOPENED')
             OR g.routing_lane = 'HUMAN_QUEUE'
             OR g.routing_lane IS NULL
             {ai_clause}
          )
    """
    with _connect() as conn:
        order = "submitted_at DESC NULLS LAST, grievance_id DESC"
        if limit is None:
            rows = conn.execute(sql + " ORDER BY " + order, params).fetchall()
            summary = {}
        else:
            filters = []
            values = []
            for column, value in (("status", status), ("category_id", category_id), ("taluka_id", taluka_id)):
                if value:
                    filters.append(f"scoped.{column}=%s")
                    values.append(value)
            if lane == "PROOF_REQUIRED":
                filters.append("dispute_count>=1")
            elif lane in {"HUMAN_QUEUE","AI_LANE"}:
                filters.append("routing_lane=%s")
                values.append(lane)
            if sensitive:
                filters.append("scoped.sensitive")
            if identity:
                filters.append("scoped.identity_hiding")
            if q.strip().lstrip("#"):
                filters.append("""strpos(lower(concat_ws(' ',grievance_id,incident_code,
                    scoped.category_id,category.category,dept.department_name,taluka.taluka_name,
                    routing_reason_code,routing_lane,assigned_officer)),%s)>0""")
                values.append(q.strip().lstrip("#").lower())
            match = " AND ".join(filters) or "TRUE"
            source = f"""WITH scoped AS ({sql}), results AS (
                SELECT scoped.*, ({match}) AS matches FROM scoped
                LEFT JOIN category_master category USING(category_id)
                LEFT JOIN department_directory dept ON dept.department_id=scoped.responsible_department_id
                LEFT JOIN talukas taluka USING(taluka_id)
            )"""
            summary = conn.execute(source + """SELECT count(*) AS all,
                count(*) FILTER (WHERE routing_lane='HUMAN_QUEUE') AS human,
                count(*) FILTER (WHERE routing_lane='AI_LANE') AS ai,
                count(*) FILTER (WHERE dispute_count>=1) AS proof,
                count(*) FILTER (WHERE matches) AS total FROM results""", [*params,*values]).fetchone()
            rows = conn.execute(source + " SELECT * FROM results WHERE matches ORDER BY "+order+" LIMIT %s OFFSET %s",
                                [*params,*values,limit,offset]).fetchall()
    out = []
    for row in rows:
        item = {key: value for key, value in row.items() if key != "matches"}
        if item.get("sla_due_at"):
            item["sla_due_at"] = item["sla_due_at"].isoformat()
        item["receipt_id"] = item["grievance_id"]
        item["reason_code"] = item.get("routing_reason_code")
        item["attachment_count"] = int(item.get("attachment_count") or 0)
        item["locked"] = item.get("status") in ("DISPUTED", "REOPENED")
        if item.get("identity_hiding"):
            item["anon_relay_token"] = item.get("anon_relay_token")
        out.append(item)
    return {"grievances": out, **summary}


def _current_sla_risk(record: dict, ext: dict) -> dict | None:
    from datetime import datetime, timezone

    risk = ext.get("sla_risk")
    due = record.get("sla_due_at")
    if not isinstance(risk, dict) or due is None or due <= datetime.now(timezone.utc):
        return None
    if record.get("status") in ("RESOLVED", "CLOSED", "RESOLVED_PENDING_ACK"):
        return None
    from decimal import Decimal, InvalidOperation

    try:
        matches = Decimal(risk["deadline_key"]) == Decimal(str(due.timestamp()))
    except (KeyError, InvalidOperation, TypeError):
        return None
    return risk if matches else None


@router.get("/cases")
def case_history(
    view: str = Query(default="all", pattern="^(all|open|closed)$"),
    handling: str | None = Query(default=None, pattern="^(human|ai|assigned)$"),
    sla_at_risk: bool = Query(default=False),
    q: str = Query(default="", max_length=80),
    status: str | None = Query(default=None, max_length=32),
    category_id: str | None = Query(default=None, max_length=16),
    department_id: str | None = Query(default=None, max_length=16),
    taluka_id: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    """Every case in scope, including closed and historical ones."""
    where, params = _scope_sql(principal, include_historical=True)
    if view == "open":
        where += " AND g.is_historical = FALSE AND g.status NOT IN ('RESOLVED', 'CLOSED')"
    elif view == "closed":
        where += " AND g.status IN ('RESOLVED', 'CLOSED')"
    for column, value in (
        ("g.status", status), ("g.category_id", category_id),
        ("g.responsible_department_id", department_id), ("g.taluka_id", taluka_id),
    ):
        if value:
            where += f" AND {column} = %s"
            params.append(value)
    if handling == "human":
        where += " AND g.routing_lane = 'HUMAN_QUEUE' AND NOT g.is_historical"
    elif handling == "ai":
        where += """ AND NOT g.is_historical AND (
            g.routing_lane = 'AI_LANE' OR g.resolution_actor = 'AI_SYSTEM'
            OR EXISTS (SELECT 1 FROM audit_logs a WHERE a.grievance_id = g.grievance_id
                AND a.action IN ('resolution.agent_plan', 'resolution.demo_directory_verified'))
        )"""
    elif handling == "assigned":
        where += """ AND NOT g.is_historical AND g.status = 'WAITING_ON_DEPT'
            AND (g.ext_metadata->>'department_assignment_pending') IS DISTINCT FROM 'true'"""
    current_risk = """g.sla_due_at > NOW() AND g.status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK')
        AND CASE WHEN g.ext_metadata->'sla_risk'->>'deadline_key' ~ '^[0-9]+([.][0-9]+)?$'
                 THEN (g.ext_metadata->'sla_risk'->>'deadline_key')::numeric END = EXTRACT(EPOCH FROM g.sla_due_at)"""
    if sla_at_risk:
        where += f" AND ({current_risk})"
    if q.strip():
        needle = q.strip().lstrip("#").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where += (
            " AND (g.grievance_id ILIKE %s OR i.incident_code ILIKE %s OR g.scrubbed_summary ILIKE %s)"
        )
        params.extend([f"%{needle}%"] * 3)
    order = "g.is_historical, COALESCE(g.submitted_at, g.occurred_at) DESC NULLS LAST, g.grievance_id DESC"
    if sla_at_risk:
        order = "g.sla_due_at ASC NULLS LAST, " + order
    with _connect(readonly=principal.is_super_admin) as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM grievances g LEFT JOIN incidents i ON i.incident_id = g.incident_id WHERE {where}",
            params,
        ).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT g.grievance_id, i.incident_code, g.status, g.category_id, g.responsible_department_id,
                   g.taluka_id, g.priority, g.sensitive, g.identity_hiding, g.is_historical, g.routing_lane,
                   g.dispute_count, g.scrubbed_summary AS summary, g.resolution_text,
                   COALESCE(({current_risk}), FALSE) AS sla_at_risk,
                   COALESCE(g.submitted_at, g.occurred_at) AS submitted_at, g.resolved_at, g.updated_at, g.sla_due_at
            FROM grievances g
            LEFT JOIN incidents i ON i.incident_id = g.incident_id
            WHERE {where}
            ORDER BY {order}
            LIMIT %s OFFSET %s
            """,
            [*params, limit, offset],
        ).fetchall()
    cases = []
    for row in rows:
        item = dict(row)
        for key in ("submitted_at", "resolved_at", "updated_at", "sla_due_at"):
            item[key] = _iso(item.get(key))
        cases.append(item)
    return {"cases": cases, "total": total}


@router.patch("/grievances/{grievance_id}")
def edit_case(
    grievance_id: str, req: CaseEditRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """Super admin correction of what the citizen reported. Text is PII-scrubbed."""
    require_super_admin_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    from nivaran_catalog.provider import CatalogProvider

    from security import new_relay_alias, scrub_text

    sent = req.model_dump(exclude_unset=True, exclude={"reason"})
    changes: dict[str, Any] = {}
    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        for field, column in (
            ("locality", "broad_location_locality"), ("address", "address"), ("nearby_landmark", "nearby_landmark"),
        ):
            if field in sent:
                changes[column] = (sent[field] or "").strip() or None
        if sent.get("complaint_text"):
            text = scrub_text(sent["complaint_text"].strip())
            changes["complaint_text"] = changes["scrubbed_summary"] = text
        if sent.get("taluka_id"):
            taluka = conn.execute(
                "SELECT taluka_name FROM talukas WHERE taluka_id = %s", (sent["taluka_id"],)
            ).fetchone()
            if not taluka:
                raise HTTPException(status_code=422, detail="unknown taluka")
            changes.update(
                taluka_id=sent["taluka_id"], broad_location_taluka=taluka["taluka_name"], needs_location_triage=False
            )
        if sent.get("category_id") and sent["category_id"] != record["category_id"]:
            policy = CatalogProvider().category(sent["category_id"])
            if policy is None:
                raise HTTPException(status_code=422, detail="unknown category")
            changes["category_id"] = policy.category_id
            # Protection can be added by a correction, never removed by one.
            if policy.sensitive or policy.identity_hiding:
                changes.update(
                    sensitive=bool(record["sensitive"] or policy.sensitive),
                    identity_hiding=bool(record["identity_hiding"] or policy.identity_hiding),
                    privacy_mode="MASKED_RELAY",
                    anon_relay_token=record.get("anon_relay_token") or new_relay_alias(),
                    routing_lane="HUMAN_QUEUE",
                    solver_path="HUMAN",
                    human_review=True,
                    routing_reason_code="POLICY_LOCK_SENSITIVE" if policy.sensitive else "POLICY_LOCK_IDENTITY_HIDING",
                )
        changes = {k: v for k, v in changes.items() if record.get(k) != v}
        if not changes:
            raise HTTPException(status_code=409, detail="nothing was changed")
        # Column names come only from the fixed keys above.
        assignments = ", ".join(f"{column} = %s" for column in changes)
        conn.execute(
            f"UPDATE grievances SET {assignments}, updated_at = NOW() WHERE grievance_id = %s",
            [*changes.values(), grievance_id],
        )
        from nivaran_catalog.live_policy import current
        engine = current(conn)
        if engine and not record["is_historical"]:
            from services.tools.policy_runtime import apply_case, refresh_incident
            if record.get("incident_id"):
                refresh_incident(conn,record["incident_id"])
            else:
                corrected = conn.execute("SELECT * FROM grievances WHERE grievance_id=%s",(grievance_id,)).fetchone()
                apply_case(conn,corrected,engine,record_history=False)
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.edit_case",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="CASE_CORRECTED",
            metadata={"fields": sorted(changes), "reason": scrub_text(req.reason)},
        )
        conn.commit()
    return {"grievance_id": grievance_id, "updated": sorted(changes)}


@router.post("/grievances/{grievance_id}/resolve")
def resolve_one(
    grievance_id: str,
    req: ResolveRequest,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s AND is_historical = FALSE FOR UPDATE",
            (grievance_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="grievance not found")
        _scope_grievance(principal, dict(row))
        if row["status"] in ("DISPUTED", "REOPENED"):
            raise HTTPException(status_code=409, detail="reopen the disputed ticket before resolving it")
        if row["status"] in ("CLOSED", "RESOLVED_PENDING_ACK"):
            raise HTTPException(status_code=409, detail="grievance is already closed")
        _enforce_proof_if_required(conn, dict(row))
        conn.execute(
            """
            UPDATE grievances
            SET status = 'RESOLVED_PENDING_ACK', resolution_text = %s, resolution_actor = 'HUMAN_OFFICER',
                ai_auto_closed = FALSE, resolved_at = NOW(), updated_at = NOW()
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
        solver, _ = _resolution_solver(conn)
        solver.request_citizen_confirmation(grievance_id)
        finished = _finish_open_tasks(conn, grievance_id, principal.username)
        _refresh_incident(conn, row["incident_id"])
        conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
            VALUES (%s, 'HUMAN_OFFICER', %s, 'officer.resolve', %s, 'OFFICER_RESOLVE', %s::jsonb)
            """,
            (principal.username, principal.user_id, grievance_id, json.dumps({"tasks_completed": finished})),
        )
        conn.commit()
    return {"grievance_id": grievance_id, "status": "RESOLVED_PENDING_ACK"}


@router.post("/incidents/{incident_code}/close")
def close_incident(
    incident_code: str,
    req: ResolveRequest,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    skipped: list[str] = []
    closed: list[str] = []
    with _connect() as conn:
        members = conn.execute(
            """
            SELECT g.grievance_id, g.status, g.sensitive, g.identity_hiding,
                   g.responsible_department_id, g.taluka_id, g.dispute_count, g.incident_id
            FROM grievances g
            JOIN incidents i ON i.incident_id = g.incident_id
            WHERE i.incident_code = %s AND g.is_historical = FALSE
            ORDER BY g.grievance_id FOR UPDATE OF g
            """,
            (incident_code,),
        ).fetchall()
        if not members:
            raise HTTPException(status_code=404, detail="incident not found")
        in_scope = 0
        for row in members:
            if principal.department_id and row["responsible_department_id"] != principal.department_id:
                skipped.append(row["grievance_id"])
                continue
            if principal.taluka_scope and row.get("taluka_id") != principal.taluka_scope:
                skipped.append(row["grievance_id"])
                continue
            in_scope += 1
            if row["status"] in ("DISPUTED", "REOPENED") or row["sensitive"] or row["identity_hiding"]:
                skipped.append(row["grievance_id"])
                continue
            if row["status"] in ("RESOLVED", "CLOSED", "RESOLVED_PENDING_ACK"):
                continue  # never overwrite an earlier resolution
            if req.grievance_ids and row["grievance_id"] not in req.grievance_ids:
                continue
            if int(row["dispute_count"] or 0) >= 1 and _resolution_proof_count(conn, row["grievance_id"]) == 0:
                skipped.append(row["grievance_id"])  # completion photo still owed to the citizen
                continue
            conn.execute(
                """
                UPDATE grievances
                SET status = 'RESOLVED_PENDING_ACK', resolution_text = %s, resolution_actor = 'HUMAN_OFFICER',
                    ai_auto_closed = FALSE, resolved_at = NOW(), updated_at = NOW()
                WHERE grievance_id = %s
                """,
                (req.resolution_text, row["grievance_id"]),
            )
            solver, _ = _resolution_solver(conn)
            solver.request_citizen_confirmation(row["grievance_id"])
            closed.append(row["grievance_id"])
            finished = _finish_open_tasks(conn, row["grievance_id"], principal.username)
            conn.execute(
                """
                INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
                VALUES (%s, 'HUMAN_OFFICER', %s, 'officer.incident_close', %s, 'INCIDENT_CLOSE', %s::jsonb)
                """,
                (
                    principal.username,
                    principal.user_id,
                    row["grievance_id"],
                    json.dumps({"incident_code": incident_code, "tasks_completed": finished}),
                ),
            )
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
        if in_scope == 0:
            raise HTTPException(status_code=403, detail="incident outside officer scope")
        if closed:
            _refresh_incident(conn, members[0]["incident_id"])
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
        "read_only": principal.is_read_only,
        "by_department": [dict(r) for r in by_dept],
        "by_taluka": [dict(r) for r in by_taluka],
        "dept_taluka": [dict(r) for r in dept_taluka],
        "volume": dict(vol) if vol else {},
        "escalations": [dict(r) for r in escalations],
        "queue_health": [dict(r) for r in queue_health],
        "post_closure_spikes": spikes,
    }


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def _case_attachments(grievance_id: str | None) -> list[dict]:
    if not grievance_id:
        return []
    try:
        from deps import get_repo

        rows = get_repo().list_attachments_for_grievance(grievance_id)
    except Exception:
        return []
    return [
        {
            "id": item.id,
            "mime_type": item.mime_type,
            "size_bytes": item.size_bytes,
            "preview_url": f"/api/attachments/{item.id}",
            "kind": getattr(item, "kind", "citizen") or "citizen",
            "uploaded_at": item.uploaded_at.isoformat() if item.uploaded_at else None,
        }
        for item in rows
        if (getattr(item, "kind", "citizen") or "citizen") != "resolution_proof"
    ]


def _resolution_proof_count(conn, grievance_id: str) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM grievance_attachments
        WHERE grievance_id = %s AND COALESCE(kind, 'citizen') = 'resolution_proof'
        """,
        (grievance_id,),
    ).fetchone()
    return int((row["n"] if isinstance(row, dict) else row[0]) or 0)


def _enforce_proof_if_required(conn, record: dict) -> None:
    dispute_count = int(record.get("dispute_count") or 0)
    if dispute_count >= 1 and _resolution_proof_count(conn, record["grievance_id"]) == 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "Resolution proof photo is required after a citizen dispute — "
                "upload a completion photo first"
            ),
        )


def _scope_grievance(principal: OfficerPrincipal, row: dict) -> None:
    from domain.incident_desk import enabled

    if enabled() and not principal.can_review_protected_cases and (row.get("sensitive") or row.get("identity_hiding")):
        raise HTTPException(status_code=403, detail="sensitive ticket hidden")
    if principal.is_super_admin:
        return
    if not principal.is_resolving_officer and (row.get("ext_metadata") or {}).get("department_assignment_pending"):
        raise HTTPException(status_code=403, detail="case is awaiting central assignment")
    if principal.department_id and row.get("responsible_department_id") != principal.department_id:
        raise HTTPException(status_code=403, detail="outside department scope")
    if principal.taluka_scope and row.get("taluka_id") != principal.taluka_scope:
        raise HTTPException(status_code=403, detail="outside taluka scope")
    if not principal.can_review_protected_cases and (row.get("sensitive") or row.get("identity_hiding")):
        raise HTTPException(status_code=403, detail="sensitive ticket hidden")


@router.get("/grievances/{grievance_id}")
def case_detail(grievance_id: str, response: Response, principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    with _connect(readonly=principal.is_super_admin) as conn:
        row = conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s",
            (grievance_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="grievance not found")
        record = dict(row)
        _scope_grievance(principal, record)
        citizen_contact = None
        from domain.incident_desk import enabled as incident_desks_enabled
        if principal.role == "OFFICER" and not incident_desks_enabled():
            from domain.officer_contacts import legacy_contact
            citizen_contact = legacy_contact(conn, grievance_id, principal)
        if citizen_contact is None and (
            record.get("privacy_mode") in ("ANONYMOUS", "MASKED_RELAY")
            or record.get("sensitive") or record.get("identity_hiding")
        ):
            citizen_contact = {"state": "WITHHELD"}
        precedent_ids = list(record.get("precedent_ids") or [])
        precedent_scores = list(record.get("precedent_scores") or [])
        precedents = []
        if precedent_ids:
            precedents = conn.execute(
                """
                SELECT grievance_id, category_id, taluka_id, status, resolution_text, complaint_text,
                       sensitive, identity_hiding
                FROM grievances
                WHERE grievance_id = ANY(%s)
                """,
                (precedent_ids,),
            ).fetchall()
        audit = conn.execute(
            """
            SELECT actor, actor_type, actor_id, action, reason_code, metadata, created_at
            FROM audit_logs
            WHERE grievance_id = %s
            ORDER BY created_at ASC
            """,
            (grievance_id,),
        ).fetchall()
        incident_code = record.get("duplicate_cluster_id")
        links = []
        if record.get("incident_id"):
            inc_row = conn.execute(
                "SELECT incident_code FROM incidents WHERE incident_id = %s",
                (record["incident_id"],),
            ).fetchone()
            if inc_row:
                incident_code = inc_row["incident_code"]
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
        att_rows = conn.execute(
            """
            SELECT id, mime_type, size_bytes, uploaded_at,
                   COALESCE(kind, 'citizen') AS kind, uploaded_by, caption
            FROM grievance_attachments
            WHERE grievance_id = %s
            ORDER BY uploaded_at ASC
            """,
            (grievance_id,),
        ).fetchall()
        all_attachments = [
            {
                "id": str(a["id"]),
                "mime_type": a["mime_type"],
                "size_bytes": int(a["size_bytes"]),
                "preview_url": f"/api/attachments/{a['id']}",
                "kind": a.get("kind") or "citizen",
                "uploaded_by": a.get("uploaded_by"),
                "caption": a.get("caption"),
                "uploaded_at": a["uploaded_at"].isoformat() if a.get("uploaded_at") else None,
            }
            for a in att_rows
        ]
        attachments = [a for a in all_attachments if a["kind"] != "resolution_proof"] or _case_attachments(
            record.get("grievance_id")
        )
        resolution_photos = [a for a in all_attachments if a["kind"] == "resolution_proof"]
        task_rows = conn.execute(
            """
            SELECT action_type, status, due_at, created_at, updated_at
            FROM department_tasks WHERE grievance_id = %s ORDER BY created_at
            """,
            (grievance_id,),
        ).fetchall()
        names = conn.execute(
            """
            SELECT (SELECT department_name FROM department_directory WHERE department_id = %s) AS department,
                   (SELECT category || ' – ' || subcategory FROM category_master WHERE category_id = %s) AS category
            """,
            (record["responsible_department_id"], record["category_id"]),
        ).fetchone() or {}
        draft_note = None
        for entry in reversed(list(audit)):
            meta = entry["metadata"] if isinstance(entry, dict) else None
            if isinstance(meta, str):
                meta = json.loads(meta)
            if isinstance(meta, dict) and meta.get("draft_note"):
                draft_note = meta.get("draft_note")
                break
    by_id = {dict(p)["grievance_id"]: dict(p) for p in precedents}
    score_map = {
        gid: float(precedent_scores[idx])
        for idx, gid in enumerate(precedent_ids)
        if idx < len(precedent_scores) and precedent_scores[idx] is not None
    }
    safe_precedents = []
    for gid in precedent_ids:
        item = by_id.get(gid)
        if not item:
            continue
        if item.get("status") not in {"RESOLVED", "CLOSED"} or item.get("sensitive") or item.get("identity_hiding"):
            continue
        safe_precedents.append(
            {
                "grievance_id": item["grievance_id"],
                "category_id": item["category_id"],
                "taluka_id": item.get("taluka_id"),
                "similarity": score_map.get(gid),
                "resolution_text": item.get("resolution_text"),
                "complaint_text": item.get("complaint_text"),
            }
        )
    from nivaran_catalog.sentiment import classify_sentiment, normalize_sentiment

    ext = record.get("ext_metadata") if isinstance(record.get("ext_metadata"), dict) else {}
    steps = [dict(a) for a in audit]
    return {
        "grievance_id": record["grievance_id"],
        "is_historical": bool(record.get("is_historical")),
        "submitted_at": _iso(record.get("submitted_at") or record.get("occurred_at")),
        "resolved_at": _iso(record.get("resolved_at")),
        "progress": build_progress(record, [dict(t) for t in task_rows], steps),
        "explanation": explain(
            record, department=names.get("department"), category=names.get("category"), audit=steps
        ),
        "receipt_id": record["grievance_id"],
        "citizen_contact": citizen_contact,
        "incident_code": incident_code,
        "summary": record.get("scrubbed_summary"),
        "sentiment": normalize_sentiment(ext.get("sentiment"))
        or classify_sentiment(record.get("complaint_text") or record.get("scrubbed_summary")),
        "priority": record.get("priority"),
        "sla_breached": bool(record.get("sla_breached")),
        "sla_risk": _current_sla_risk(record, ext),
        "trace_url": record.get("langfuse_trace_url"),
        "status": record["status"],
        "category_id": record["category_id"],
        "department_id": record["responsible_department_id"],
        "department_assignment_pending": bool(ext.get("department_assignment_pending")),
        "suggested_department_id": ext.get("suggested_department_id"),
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
        "precedent_ids": precedent_ids,
        "precedent_scores": precedent_scores,
        "best_active_cosine": record.get("best_active_cosine"),
        "cluster_decision": record.get("cluster_decision"),
        "threshold_used": record.get("threshold_used"),
        "candidate_incident_id": record.get("candidate_incident_id"),
        "is_compound": record.get("is_compound"),
        "secondary_category_ids": list(record.get("secondary_category_ids") or []),
        "needs_location_triage": record.get("needs_location_triage"),
        "address": record.get("address"),
        "nearby_landmark": record.get("nearby_landmark"),
        "locality": record.get("broad_location_locality"),
        "latitude": record.get("latitude"),
        "longitude": record.get("longitude"),
        "location_source": record.get("location_source"),
        "attachments": attachments,
        "resolution_photos": resolution_photos,
        "dispute_count": int(record.get("dispute_count") or 0),
        "proof_photo_required": int(record.get("dispute_count") or 0) >= 1,
        "solver_path": record.get("solver_path"),
        "resolution_actor": record.get("resolution_actor"),
        "human_review": bool(record.get("human_review")),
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
                "actor_id": a.get("actor_id"),
                "action": a["action"],
                "reason_code": a["reason_code"],
                "metadata": a.get("metadata") if isinstance(a.get("metadata"), dict) else None,
                "created_at": a["created_at"].isoformat() if a.get("created_at") else None,
            }
            for a in audit
        ],
        "incident_links": [dict(l) for l in links],
    }


@router.get("/grievances/{grievance_id}/pin-address")
def case_pin_address(
    grievance_id: str, response: Response, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """Readable address for a case that has only a GPS pin. Not stored."""
    from domain.google_geocoding import describe_pin

    with _connect(readonly=principal.is_super_admin) as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id, allow_historical=True)
    response.headers["Cache-Control"] = "no-store"
    return {"address": describe_pin(record), "source": "Google Maps"}


@router.post("/grievances/{grievance_id}/assign")
def assign_one(
    grievance_id: str,
    req: AssignRequest,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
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
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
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


class AiReviewRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


@router.post("/grievances/{grievance_id}/reopen-ai-review")
def reopen_ai_review(
    grievance_id: str, req: AiReviewRequest, principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    if not (principal.is_resolving_officer or principal.is_super_admin):
        raise HTTPException(status_code=403, detail="central review required")
    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        if record.get("solver_path") != "AI" and record.get("resolution_actor") != "AI_SYSTEM":
            raise HTTPException(status_code=409, detail="case has no AI resolution history")
        if record["status"] not in ("CLOSED", "RESOLVED", "RESOLVED_PENDING_ACK"):
            raise HTTPException(status_code=409, detail="only a resolved case can be reopened for AI review")
        conn.execute(
            """UPDATE grievances SET status = 'IN_REVIEW', routing_lane = 'HUMAN_QUEUE',
               routing_reason_code = 'AI_REVIEW_REOPEN', human_review = TRUE, solver_path = 'HUMAN',
               resolved_at = NULL, resolution_text = NULL, resolution_actor = NULL, ai_auto_closed = FALSE,
               updated_at = NOW() WHERE grievance_id = %s""",
            (grievance_id,),
        )
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.reopen_ai_review", grievance_id=grievance_id, actor=principal.username,
            actor_type="HUMAN_OFFICER", actor_id=principal.user_id, reason_code="AI_REVIEW_REOPEN",
            metadata={"reason": req.reason.strip(), "previous_status": record["status"],
                      "previous_resolution": record.get("resolution_text")},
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
def _load_scoped_grievance(
    conn, principal: OfficerPrincipal, grievance_id: str, *, allow_historical: bool = False
) -> dict:
    """Load a case the officer may see. Historical records are view-only."""
    sql = "SELECT * FROM grievances WHERE grievance_id = %s"
    if not allow_historical:
        sql += " FOR UPDATE"
    row = conn.execute(sql, (grievance_id,)).fetchone()
    if not row or (row.get("is_historical") and not allow_historical):
        raise HTTPException(status_code=404, detail="grievance not found")
    record = dict(row)
    _scope_grievance(principal, record)
    return record


@router.get("/grievances/{grievance_id}/tasks")
def list_tasks(grievance_id: str, principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    """view department tasks + their status for a grievance (get_task_status)."""
    with _connect(readonly=principal.is_super_admin) as conn:
        _load_scoped_grievance(conn, principal, grievance_id, allow_historical=True)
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
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    from datetime import datetime, timedelta, timezone

    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        if record["status"] in ("CLOSED", "RESOLVED", "RESOLVED_PENDING_ACK", "DISPUTED"):
            raise HTTPException(status_code=409, detail="This case cannot accept a new work order in its current state")
        if conn.execute(
            "SELECT 1 FROM department_tasks WHERE grievance_id = %s AND status <> 'done' LIMIT 1",
            (grievance_id,),
        ).fetchone():
            raise HTTPException(status_code=409, detail="The case already has an active department work order")
        solver, store = _resolution_solver(conn)
        entry = solver.get_resolution_playbook(record.get("category_id"))
        action_type = req.action_type or (entry.action_type if entry else "inspection")
        department_id = req.department_id or record.get("responsible_department_id") or (
            entry.department_id if entry else "D020"
        )
        pending = bool((record.get("ext_metadata") or {}).get("department_assignment_pending"))
        if pending and not (principal.is_resolving_officer or principal.is_super_admin):
            raise HTTPException(status_code=403, detail="central assignment required")
        if pending and not conn.execute(
            "SELECT 1 FROM department_directory WHERE department_id = %s", (department_id,),
        ).fetchone():
            raise HTTPException(status_code=422, detail="unknown department")
        if not pending and req.department_id and req.department_id != record.get("responsible_department_id"):
            raise HTTPException(status_code=409, detail="Forward the case to that department before dispatching work")
        due_days = req.due_days or (entry.default_sla_days if entry else 5)
        due_at = datetime.now(timezone.utc) + timedelta(days=max(1, int(due_days)))
        task = solver.create_department_task(
            grievance_id,
            department_id=department_id,
            action_type=action_type,
            due_at=due_at,
            notes=req.notes,
        )
        store.update_grievance(
            grievance_id, status="WAITING_ON_DEPT", responsible_department_id=department_id,
            sla_due_at=due_at, solver_path="HUMAN", routing_lane="HUMAN_QUEUE", human_review=True,
        )
        if pending:
            conn.execute(
                "UPDATE grievances SET ext_metadata = ext_metadata - 'department_assignment_pending' "
                "WHERE grievance_id = %s",
                (grievance_id,),
            )
        store.dispatch_department_outbox(grievance_id, department_id, {
            "grievance_id": grievance_id, "department_id": department_id,
            "task_id": task.task_id, "action_type": action_type, "due_at": due_at.isoformat(),
        })
        store.write_audit_log(
            "officer.dispatch_field_team",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="CENTRAL_ASSIGNMENT" if pending else "FIELD_DISPATCH",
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
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    with _connect() as conn:
        solver, store = _resolution_solver(conn)
        task = store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="task not found")
        record = _load_scoped_grievance(conn, principal, task.grievance_id)
        if record["status"] in ("CLOSED", "RESOLVED_PENDING_ACK"):
            raise HTTPException(status_code=409, detail="Case is closed or awaiting citizen confirmation")
        if req.status == "done":
            _enforce_proof_if_required(conn, record)
        try:
            store.set_task_status(task_id, req.status, actor=principal.username, notes=req.notes)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if req.status == "done" and req.notes:
            conn.execute(
                "UPDATE grievances SET resolution_text = COALESCE(%s, resolution_text), updated_at = NOW() WHERE grievance_id = %s",
                (req.notes.strip(), task.grievance_id),
            )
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
        if req.status == "done" and not conn.execute(
            "SELECT 1 FROM department_tasks WHERE grievance_id = %s AND status <> 'done' LIMIT 1",
            (task.grievance_id,),
        ).fetchone():
            notified = solver.on_task_done(task.grievance_id, task_id)
            _refresh_incident(conn, record.get("incident_id"))
        conn.commit()
    return {"task_id": task_id, "grievance_id": task.grievance_id, "status": req.status,
            "confirmation_notified": notified}


@router.post("/grievances/{grievance_id}/reroute-department")
def reroute_department(
    grievance_id: str, req: RerouteDepartmentRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """assign_department / reroute_department: set responsible_department_id + audit."""
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        if (record.get("ext_metadata") or {}).get("department_assignment_pending"):
            raise HTTPException(status_code=409, detail="Issue a work order to assign this case")
        prev_dept = record.get("responsible_department_id")
        if record["status"] in ("RESOLVED", "CLOSED", "RESOLVED_PENDING_ACK"):
            raise HTTPException(status_code=409, detail="a resolved grievance cannot be forwarded")
        if req.department_id == prev_dept:
            raise HTTPException(status_code=409, detail="grievance is already with this department")
        known = conn.execute(
            "SELECT 1 AS ok FROM department_directory WHERE department_id = %s", (req.department_id,)
        ).fetchone()
        if not known:
            raise HTTPException(status_code=422, detail="unknown department")
        conn.execute(
            "UPDATE grievances SET responsible_department_id = %s, updated_at = NOW() WHERE grievance_id = %s",
            (req.department_id, grievance_id),
        )
        conn.execute(
            """
            UPDATE department_tasks
            SET department_id = %s,
                notes = CONCAT_WS(E'\n', notes, %s::text),
                updated_at = NOW()
            WHERE grievance_id = %s AND status IN ('pending', 'in_progress')
            """,
            (
                req.department_id,
                f"Forwarded from {prev_dept}: {req.reason}" if req.reason else f"Forwarded from {prev_dept}",
                grievance_id,
            ),
        )
        conn.execute(
            """
            INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
            VALUES (%s, 'DEPT_DISPATCH', 'GRIEVANCE', %s, %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (
                f"reroute:{grievance_id}:{req.department_id}:{int(time.time())}",
                grievance_id,
                json.dumps(
                    {
                        "grievance_id": grievance_id,
                        "from_department_id": prev_dept,
                        "department_id": req.department_id,
                        "reason": req.reason,
                        "actor": principal.username,
                    }
                ),
            ),
        )
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.reroute_department",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="DEPT_REROUTE",
            metadata={"from_department_id": prev_dept, "department_id": req.department_id, "reason": req.reason},
        )
        conn.commit()
    return {
        "grievance_id": grievance_id,
        "from_department_id": prev_dept,
        "responsible_department_id": req.department_id,
    }


@router.post("/grievances/{grievance_id}/protected-review")
def start_protected_review(
    grievance_id: str, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """start_protected_review: open the human-only protected flow for a locked case."""
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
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
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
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
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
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


@router.post("/grievances/{grievance_id}/resolution-proof")
async def upload_resolution_proof(
    grievance_id: str,
    file: UploadFile = File(...),
    caption: str | None = Form(default=None),
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    """Upload department completion proof photo to S3.

    Strictly unlocked only after the citizen has disputed the grievance once.
    """
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    from domain.attachment_store import MAX_BYTES, get_attachment_store, sniff_image_mime, strip_image_metadata

    data = await file.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="empty file")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="photo exceeds 5 MB limit")
    try:
        mime_type = sniff_image_mime(data, file.content_type)
        data = strip_image_metadata(data, mime_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        dispute_count = int(record.get("dispute_count") or 0)
        if record["status"] in ("CLOSED", "RESOLVED_PENDING_ACK", "RESOLVED"):
            raise HTTPException(status_code=409, detail="Upload proof before submitting the new resolution")
        if dispute_count < 1:
            raise HTTPException(
                status_code=409,
                detail="Resolution proof photo upload unlocks only after the citizen disputes the grievance",
            )
        storage_key = get_attachment_store().save(f"resolution-proof/{grievance_id}", data, mime_type)
        att_id = str(uuid.uuid4())
        clean_caption = (caption or "").strip()[:300] or None
        row = conn.execute(
            """
            INSERT INTO grievance_attachments
                (id, draft_id, grievance_id, storage_key, mime_type, size_bytes, kind, uploaded_by, caption)
            VALUES (%s, NULL, %s, %s, %s, %s, 'resolution_proof', %s, %s)
            RETURNING id, mime_type, size_bytes, uploaded_at, kind, uploaded_by, caption
            """,
            (att_id, grievance_id, storage_key, mime_type, len(data), principal.username, clean_caption),
        ).fetchone()
        _, store = _resolution_solver(conn)
        store.write_audit_log(
            "officer.upload_resolution_proof",
            grievance_id=grievance_id,
            actor=principal.username,
            actor_type="HUMAN_OFFICER",
            actor_id=principal.user_id,
            reason_code="RESOLUTION_PROOF_UPLOADED",
            metadata={
                "attachment_id": att_id,
                "storage_key": storage_key,
                "mime_type": mime_type,
                "size_bytes": len(data),
                "dispute_count": dispute_count,
                "caption": clean_caption,
            },
        )
        conn.commit()
    item = dict(row)
    return {
        "grievance_id": grievance_id,
        "dispute_count": dispute_count,
        "attachment": {
            "id": str(item["id"]),
            "mime_type": item["mime_type"],
            "size_bytes": int(item["size_bytes"]),
            "preview_url": f"/api/attachments/{item['id']}",
            "kind": item["kind"],
            "uploaded_by": item.get("uploaded_by"),
            "caption": item.get("caption"),
            "uploaded_at": item["uploaded_at"].isoformat() if item.get("uploaded_at") else None,
        },
    }


@router.post("/grievances/{grievance_id}/close")
def human_close(
    grievance_id: str, req: HumanCloseRequest, principal: OfficerPrincipal = Depends(require_officer)
) -> dict:
    """write_resolution + close_ticket (human). Records resolution_text and
    resolution_actor=HUMAN_OFFICER. The only close path for locked cases."""
    require_officer_write(principal)
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    with _connect() as conn:
        record = _load_scoped_grievance(conn, principal, grievance_id)
        _enforce_proof_if_required(conn, record)
        solver, _ = _resolution_solver(conn)
        if record["status"] in ("CLOSED", "RESOLVED_PENDING_ACK"):
            raise HTTPException(status_code=409, detail="Case is closed or awaiting citizen confirmation")
        conn.execute(
            """UPDATE grievances SET resolution_text = %s, resolution_actor = 'HUMAN_OFFICER',
               resolved_at = NOW(), updated_at = NOW() WHERE grievance_id = %s""",
            (req.resolution_text, grievance_id),
        )
        solver.request_citizen_confirmation(grievance_id)
        _finish_open_tasks(conn, grievance_id, principal.username)
        _refresh_incident(conn, record.get("incident_id"))
        conn.commit()
    return {"grievance_id": grievance_id, "status": "RESOLVED_PENDING_ACK",
            "resolution_actor": "HUMAN_OFFICER"}


# ============================ Audit export + live updates ======================
_EXPORT_COLUMNS = (
    "created_at", "grievance_id", "actor", "actor_type", "action", "reason_code",
    "department_id", "category_id", "grievance_status",
)
_EXPORT_LIMIT = 20000


def _csv_safe(value: Any) -> str:
    """Neutralise spreadsheet formulas in exported cells."""
    text = "" if value is None else str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _audit_rows(principal: OfficerPrincipal, days: int, limit: int) -> list[dict[str, Any]]:
    """Newest audit events for the cases this officer may see (no complaint text)."""
    where, params = _scope_sql(principal)
    with _connect(readonly=principal.is_super_admin) as conn:
        rows = conn.execute(
            f"""
            SELECT a.created_at, a.grievance_id, a.actor, a.actor_type, a.action, a.reason_code,
                   g.responsible_department_id AS department_id, g.category_id, g.status AS grievance_status
            FROM audit_logs a
            JOIN grievances g ON g.grievance_id = a.grievance_id
            WHERE {where} AND a.created_at >= NOW() - make_interval(days => %s)
            ORDER BY a.created_at DESC
            LIMIT %s
            """,
            [*params, days, limit],
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/audit-log")
def audit_log(
    days: int = Query(default=30, ge=1, le=366),
    limit: int = Query(default=200, ge=1, le=500),
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict[str, Any]:
    """Scoped audit trail for the console's activity page, newest first."""
    rows = _audit_rows(principal, days, limit + 1)
    return {"events": rows[:limit], "truncated": len(rows) > limit}


@router.get("/audit-groups")
def audit_groups(
    days: int = Query(default=30, ge=1, le=366),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    actor: Literal["all", "ai", "officer"] = "all",
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict[str, Any]:
    """Activity with one entry per incident; each case and its steps sit inside it."""
    where, params = _scope_sql(principal)
    actor_filter = ""
    if actor != "all":
        is_person = "COALESCE(a.actor_type::text,'') ~* 'officer|human|citizen'"
        actor_filter = " AND " + (is_person if actor == "officer" else f"NOT ({is_person})")
    with _connect(readonly=principal.is_super_admin) as conn:
        heads = conn.execute(
            f"""
            SELECT COALESCE(i.incident_code, g.grievance_id) AS key, MAX(i.incident_code) AS incident_code,
                   MAX(a.created_at) AS last_at,count(*) OVER () AS total, ARRAY_AGG(DISTINCT g.grievance_id) AS ids
            FROM audit_logs a
            JOIN grievances g ON g.grievance_id = a.grievance_id
            LEFT JOIN incidents i ON i.incident_id = g.incident_id
            WHERE {where} AND a.created_at >= NOW() - make_interval(days => %s) {actor_filter}
            GROUP BY 1 ORDER BY last_at DESC,key DESC LIMIT %s OFFSET %s
            """,
            [*params, days, limit + 1, offset],
        ).fetchall()
        shown = [dict(h) for h in heads[:limit]]
        ids = [gid for h in shown for gid in h["ids"]]
        rows = conn.execute(
            f"""
            SELECT a.created_at, a.grievance_id, a.actor, a.actor_type, a.action, a.reason_code,
                   g.status, g.category_id, g.responsible_department_id AS department_id, g.taluka_id
            FROM audit_logs a JOIN grievances g ON g.grievance_id = a.grievance_id
            WHERE a.grievance_id = ANY(%s) {actor_filter} ORDER BY a.created_at
            """,
            (ids,),
        ).fetchall() if ids else []
    cases: dict[str, dict] = {}
    for row in rows:
        case = cases.setdefault(
            row["grievance_id"],
            {key: row[key] for key in ("grievance_id", "status", "category_id", "department_id", "taluka_id")}
            | {"events": []},
        )
        case["events"].append(
            {key: row[key] for key in ("actor", "actor_type", "action", "reason_code")}
            | {"created_at": _iso(row["created_at"])}
        )
    groups = [
        {
            "key": h["key"],
            "incident_code": h["incident_code"],
            "last_at": _iso(h["last_at"]),
            "cases": [cases[gid] for gid in h["ids"] if gid in cases],
        }
        for h in shown
    ]
    return {"groups": groups, "truncated": len(heads) > limit, "total": heads[0]["total"] if heads else offset}


@router.get("/audit-export.csv")
def audit_export(
    days: int = Query(default=30, ge=1, le=366),
    principal: OfficerPrincipal = Depends(require_officer),
) -> Response:
    """Scoped audit trail as CSV (RTI/compliance). No complaint text or metadata."""
    rows = _audit_rows(principal, days, _EXPORT_LIMIT + 1)
    truncated = len(rows) > _EXPORT_LIMIT
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_EXPORT_COLUMNS)
    for item in rows[:_EXPORT_LIMIT]:
        item["created_at"] = item["created_at"].isoformat() if item.get("created_at") else ""
        writer.writerow([_csv_safe(item.get(col)) for col in _EXPORT_COLUMNS])
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="nivaran-audit-{days}d.csv"',
            "Cache-Control": "no-store",
            "X-Export-Truncated": "true" if truncated else "false",
        },
    )


def _change_version(principal: OfficerPrincipal) -> str:
    """Opaque marker that changes whenever a case in the officer's scope changes."""
    where, params = _scope_sql(principal)
    with _connect(readonly=principal.is_super_admin) as conn:
        row = conn.execute(
            f"""
            SELECT COUNT(*) AS n, MAX(g.updated_at) AS cases,
                   (SELECT MAX(a.created_at) FROM audit_logs a
                    JOIN grievances g ON g.grievance_id = a.grievance_id WHERE {where}) AS audit
            FROM grievances g WHERE {where}
            """,
            [*params, *params],
        ).fetchone()
        work_orders = None
        if principal.role == "OFFICER" and principal.department_id:
            work_orders = conn.execute(
                """SELECT count(*) AS n,max(w.updated_at) AS changed_at
                   FROM incident_work_orders w JOIN incidents i
                     ON i.incident_id=w.incident_id AND i.work_round=w.work_round
                   WHERE w.department_id=%s AND (%s::text IS NULL OR w.taluka_id=%s)""",
                (principal.department_id,principal.taluka_scope,principal.taluka_scope),
            ).fetchone()
    version = f"{row['n']}|{row['cases']}|{row['audit']}"
    if work_orders:
        version += f"|{work_orders['n']}|{work_orders['changed_at']}"
    return version


@router.get("/events")
async def officer_events(principal: OfficerPrincipal = Depends(require_officer)) -> StreamingResponse:
    """Server-sent events: tells the console to refetch. Carries no case data.

    The stream ends after a few minutes so the client reconnects with a token
    that is validated again.
    """
    poll = float(os.environ.get("OFFICER_EVENTS_POLL_SECONDS", "5"))
    max_seconds = float(os.environ.get("OFFICER_EVENTS_MAX_SECONDS", "240"))

    async def stream():
        started = time.monotonic()
        last: str | None = None
        yield "retry: 5000\n\n"
        while True:
            try:
                version = await run_in_threadpool(_change_version, principal)
            except HTTPException:
                version = last  # database blip: keep the stream, try again
            if last is not None and version != last:
                yield 'event: change\ndata: {"changed": true}\n\n'
            else:
                yield ": keep-alive\n\n"
            last = version
            if time.monotonic() - started >= max_seconds:
                return
            await asyncio.sleep(poll)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
