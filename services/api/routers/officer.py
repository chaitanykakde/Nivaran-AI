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
               g.sensitive, g.identity_hiding, g.dispute_count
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
                "status": row["grievance_status"],
                "routing_lane": row["routing_lane"],
                "dispute_count": row["dispute_count"],
            }
        )
    return {"incidents": list(grouped.values())}


@router.get("/direct-grievances")
def direct_queue(principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    where, params = _scope_sql(principal)
    sql = f"""
        SELECT g.grievance_id, g.status, g.category_id, g.responsible_department_id,
               g.taluka_id, g.sensitive, g.identity_hiding, g.dispute_count, g.routing_lane,
               g.anon_relay_token, g.sla_due_at
        FROM grievances g
        WHERE {where}
          AND g.status NOT IN ('RESOLVED', 'CLOSED')
          AND (g.identity_hiding = TRUE OR g.sensitive = TRUE OR g.status IN ('DISPUTED', 'REOPENED'))
        ORDER BY g.sla_due_at ASC NULLS LAST
    """
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        if item.get("sla_due_at"):
            item["sla_due_at"] = item["sla_due_at"].isoformat()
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
    return {
        "read_only": principal.is_super_admin,
        "by_department": by_dept,
        "by_taluka": by_taluka,
        "post_closure_spikes": spikes,
    }


@router.post("/analytics")
@router.patch("/analytics")
@router.delete("/analytics")
def analytics_write(principal: OfficerPrincipal = Depends(require_officer)) -> dict:
    require_officer_write(principal)
    raise HTTPException(status_code=405, detail="analytics is read-only")
