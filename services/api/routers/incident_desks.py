"""Incident-first officer desks and scoped citizen clarification threads."""
from __future__ import annotations

import os

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from psycopg.types.json import Jsonb

from deps import get_repo
from domain import incident_desk as desk
from domain.citizen_auth import optional_citizen
from domain.officer_contacts import order_contacts
from guards.officer_auth import OfficerPrincipal, require_officer
from security import scrub_text
from services.tools.proof_policy import (available_proof, proof_context, requires_proof,
                                         verification_brief)
from services.tools.handoffs import HANDOFF
from .officer import _connect

router = APIRouter(tags=["incident desks"])
P = Annotated[OfficerPrincipal, Depends(require_officer)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1500)]
Desk = Literal["human-queue", "ai-handled", "sensitive-disputes", "sla-watchlist", "joint-orders", "pending-intake"]
OrderFilter = Literal["all", "disputed", "sla_at_risk", "in_progress", "completed"]
ADVISORY = "AI-Assisted — Not Verified Fact"


class Reason(BaseModel):
    reason: Note


class Dispatch(BaseModel):
    department_id: str
    instructions: Note
    is_redacted: bool = False
    proof_required: bool = True


class JointDispatch(BaseModel):
    departments: list[str] = Field(min_length=1, max_length=20)
    instructions: Note
    proof_required: bool = True
    department_instructions: dict[str, Note] = Field(default_factory=dict, max_length=20)


class Transfer(Reason):
    department_id: str


class Triage(BaseModel):
    taluka_id: str | None = None
    category_id: str | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None


class PlannerRetry(Reason):
    department_id: str


class Split(Reason):
    grievance_id: str


class RelatedIncident(Reason):
    incident_code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True,
                                                    pattern=r"^INC-\d{4}-(?:\d{1,10}|D\d{1,9})$")]


class Accept(BaseModel):
    assigned_crew_note: str | None = Field(default=None, max_length=500)


class Interim(BaseModel):
    interim_relief_note: Note


class Complete(BaseModel):
    completion_note: Note | None = None
    answers: dict[Annotated[str, StringConstraints(max_length=48)], Note] | None = Field(default=None, max_length=10)
    brief_version: int | None = Field(default=None, ge=1)


class Message(BaseModel):
    grievance_id: str
    body: Note
    work_order_id: UUID | None = None


class CitizenMessage(BaseModel):
    body: Note
    receipt_token: str | None = None


def require_desks() -> None:
    if not desk.enabled():
        raise HTTPException(404, "Incident desks are not configured")


router.dependencies.append(Depends(require_desks))

_INCIDENTS = """
SELECT i.*, c.category, c.sla_days,
       COALESCE(m.priority, 'MEDIUM') AS priority,
       COALESCE(m.protected,false) OR i.is_private_isolated AS protected,
       COALESCE(m.disputed,false) AS disputed,
       COALESCE(m.unmapped,false) OR i.taluka_id='UNMAPPED' AS unmapped,
       m.receipts, m.citizen_outcome, m.trace_url, m.latest_submitted_at,
       handoff.stage AS handoff_stage, handoff.since AS handoff_since,
       coalesce(handoff_deadline.due <= now(),false) AS handoff_delayed,
       EXTRACT(EPOCH FROM i.sla_deadline-now()) / 3600 AS remaining_hours,
       h.average_hours AS historical_department_hours,
       CASE WHEN i.sla_deadline <= now() THEN 'BREACHED'
            WHEN i.sla_deadline <= now()+interval '1 hour' THEN 'CRITICAL'
            WHEN h.average_hours * interval '1 hour' > i.sla_deadline-now()
                 OR i.sla_deadline < now()+interval '6 hours'
                 OR now() >= i.created_at+(i.sla_deadline-i.created_at)*0.75 THEN 'HIGH_RISK'
            WHEN now() >= i.created_at+(i.sla_deadline-i.created_at)*0.5 THEN 'WATCH'
            ELSE 'ON_TRACK' END AS sla_risk
FROM incidents i
JOIN category_master c ON c.category_id=i.category_id
JOIN LATERAL (
    SELECT bool_or(sensitive OR identity_hiding) AS protected,
           bool_or(status IN ('DISPUTED','REOPENED') OR routing_reason_code='DISPUTE_REOPEN') AS disputed,
           bool_or(needs_location_triage OR taluka_id IS NULL) AS unmapped,
           (array_agg(priority ORDER BY array_position(ARRAY['CRITICAL','HIGH','MEDIUM','LOW'],priority::text)))[1] AS priority,
           jsonb_agg(jsonb_build_object('grievance_id',grievance_id,'status',status,'submitted_at',submitted_at) ORDER BY submitted_at DESC,grievance_id DESC) AS receipts,
           max(submitted_at) AS latest_submitted_at,
           CASE WHEN bool_or(status IN ('DISPUTED','REOPENED') OR routing_reason_code='DISPUTE_REOPEN') THEN 'DISPUTED'
                WHEN bool_and(citizen_feedback='SATISFIED') THEN 'CONFIRMED' ELSE 'PENDING' END AS citizen_outcome,
           max(langfuse_trace_url) AS trace_url
    FROM grievances WHERE incident_id=i.incident_id AND NOT is_historical
) m ON m.receipts IS NOT NULL
LEFT JOIN LATERAL (
    SELECT avg(extract(epoch from (resolved_at-submitted_at))/3600) AS average_hours
    FROM grievances WHERE responsible_department_id=i.department_id AND is_historical AND NOT sensitive
       AND NOT identity_hiding AND NOT precedent_excluded AND resolved_at>submitted_at
) h ON true
""" + HANDOFF


@router.get("/api/officer/urgent-drafts")
def urgent_drafts(p: P):
    desk.central(p)
    with _connect(readonly=True) as db:
        rows = db.execute("""
            SELECT d.draft_id, d.status, d.urgency, d.citizen_activity_at,
                   EXISTS (SELECT 1 FROM draft_reminders r WHERE r.draft_id=d.draft_id
                           AND r.activity_at=d.citizen_activity_at AND r.delivered_at IS NOT NULL) AS reminded
            FROM intake_drafts d
            WHERE d.channel='WEB' AND nullif(d.ext_metadata->>'citizen_id','') IS NOT NULL
              AND d.status IN ('NEEDS_INFO','AWAITING_CONFIRM') AND d.expires_at>now()
              AND (d.privacy_mode='MASKED_RELAY' OR d.urgency='CRITICAL')
              AND d.citizen_activity_at<=now()-interval '1 hour'
            ORDER BY d.citizen_activity_at LIMIT 50
        """).fetchall()
    return {"drafts":rows}


@router.get("/api/officer/hotspots")
def recurring_hotspots(p: P, limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0)):
    desk.central(p)
    from domain.location_geo import TALUKA_CENTROIDS

    with _connect(readonly=True) as db:
        rows = db.execute("""
            SELECT i.incident_code, c.category, t.taluka_name, i.recurrence_count, count(*) OVER () AS total,
                   i.enrichment_snapshot->>'recurrence_uncertainty' AS uncertainty,
                   place.locality, place.latitude, place.longitude,
                   COALESCE(history.cases, '[]'::jsonb) AS cases
            FROM incidents i
            JOIN category_master c USING(category_id)
            LEFT JOIN talukas t USING(taluka_id)
            JOIN LATERAL (
                SELECT min(g.broad_location_locality) AS locality,
                       round(avg(g.latitude)::numeric, 2)::float AS latitude,
                       round(avg(g.longitude)::numeric, 2)::float AS longitude
                FROM grievances g WHERE g.incident_id=i.incident_id AND NOT g.is_historical
            ) place ON true
            LEFT JOIN LATERAL (
                SELECT jsonb_agg(jsonb_build_object('incident_code', prior.incident_code,
                    'resolved_at', prior.resolved_at, 'locality', citation->>'locality')
                    ORDER BY prior.resolved_at DESC) AS cases
                FROM jsonb_array_elements(COALESCE(i.enrichment_snapshot->'recurrence_evidence','[]'::jsonb)) citation
                JOIN incidents prior ON prior.incident_code=citation->>'incident_code'
                WHERE NOT prior.is_private_isolated AND NOT EXISTS (
                    SELECT 1 FROM grievances g WHERE g.incident_id=prior.incident_id
                    AND (g.sensitive OR g.identity_hiding OR g.precedent_excluded)
                )
            ) history ON true
            WHERE i.is_chronic_hotspot AND NOT i.is_private_isolated
              AND NOT (c.sensitive OR c.identity_hiding)
              AND NOT EXISTS (
                SELECT 1 FROM grievances g WHERE g.incident_id=i.incident_id
                  AND (g.sensitive OR g.identity_hiding OR g.precedent_excluded)
              )
            ORDER BY i.enriched_at DESC NULLS LAST, i.incident_code DESC LIMIT %s OFFSET %s
        """, (limit, offset)).fetchall()
    for row in rows:
        if row["latitude"] is None or row["longitude"] is None:
            row["latitude"], row["longitude"] = TALUKA_CENTROIDS.get(row["taluka_name"], (None, None))
            row["map_precision"] = "Taluka center" if row["latitude"] is not None else None
        else:
            row["map_precision"] = "Approximate area"
    total = rows[0]["total"] if rows else offset
    for row in rows:
        row.pop("total")
    return {"hotspots": rows, "total": total}


@router.get("/api/officer/hotspots/most-reported")
def most_reported_open_incidents(p: P, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    desk.central(p)
    with _connect(readonly=True) as db:
        rows = db.execute("""
            WITH ranked AS (
                SELECT i.incident_id, i.incident_code, i.status, c.category, t.taluka_name,
                       count(*) AS complaint_count, count(*) OVER () AS total, max(g.submitted_at) AS latest_report_at,
                       min(nullif(trim(g.broad_location_locality), '')) AS locality,
                       jsonb_agg(jsonb_build_object('grievance_id', g.grievance_id,
                           'submitted_at', g.submitted_at)
                           ORDER BY g.submitted_at DESC, g.grievance_id DESC) AS complaints
                FROM incidents i
                JOIN category_master c USING (category_id)
                LEFT JOIN talukas t USING (taluka_id)
                JOIN grievances g ON g.incident_id=i.incident_id AND NOT g.is_historical
                WHERE i.status NOT IN ('RESOLVED', 'RESOLVED_PENDING_ACK', 'CLOSED')
                  AND NOT i.provisional AND NOT i.is_private_isolated
                  AND NOT (c.sensitive OR c.identity_hiding)
                GROUP BY i.incident_id, c.category, t.taluka_name
                HAVING count(*) >= 2 AND NOT bool_or(g.sensitive OR g.identity_hiding
                    OR g.precedent_excluded OR g.anon_relay_token IS NOT NULL)
                ORDER BY complaint_count DESC, latest_report_at DESC, i.incident_code DESC
                LIMIT %s OFFSET %s
            )
            SELECT r.incident_code, r.status, r.category, r.taluka_name, r.locality,
                   r.complaint_count, r.latest_report_at, r.complaints, r.total,
                   pin.latitude, pin.longitude
            FROM ranked r
            LEFT JOIN LATERAL (
                SELECT round(g.latitude::numeric, 3)::float AS latitude,
                       round(g.longitude::numeric, 3)::float AS longitude
                FROM grievances g
                WHERE g.incident_id=r.incident_id AND NOT g.is_historical
                  AND g.latitude BETWEEN -90 AND 90 AND g.longitude BETWEEN -180 AND 180
                ORDER BY g.submitted_at, g.grievance_id LIMIT 1
            ) pin ON true
            ORDER BY r.complaint_count DESC, r.latest_report_at DESC, r.incident_code DESC
        """, (limit, offset)).fetchall()
    total = rows[0]["total"] if rows else offset
    for row in rows:
        row.pop("total")
    return {"incidents": rows, "total": total}


_QUEUE_SCOPES = {
    "human-queue": "routing_lane='HUMAN_QUEUE' AND (protected OR NOT disputed) AND status NOT IN ('RESOLVED','RESOLVED_PENDING_ACK','CLOSED')",
    "ai-handled": "routing_lane='AI_LANE'",
    "sensitive-disputes": "routing_lane='HUMAN_QUEUE' AND (protected OR disputed)",
    "sla-watchlist": "(handoff_delayed OR sla_risk<>'ON_TRACK') AND status NOT IN ('RESOLVED','RESOLVED_PENDING_ACK','CLOSED')",
    "joint-orders": "joint_work_order",
    "pending-intake": "routing_lane IS NULL AND provisional",
}


@router.get("/api/officer/desk-summary")
def desk_summary(p: P):
    desk.central(p)
    human = _QUEUE_SCOPES["human-queue"]
    protected = _QUEUE_SCOPES["sensitive-disputes"]
    sla = _QUEUE_SCOPES["sla-watchlist"]
    with _connect(readonly=True) as db:
        return db.execute(
            f"""SELECT count(*) FILTER (WHERE {human}) AS human,
                count(*) FILTER (WHERE {human} AND status='READY_FOR_CENTRAL_APPROVAL') AS ready,
                count(*) FILTER (WHERE {protected}) AS protected,
                count(*) FILTER (WHERE {sla} AND (%s OR NOT protected)) AS sla
                FROM ({_INCIDENTS}) q""", (p.can_review_protected_cases,),
        ).fetchone()


@router.get("/api/officer/incidents/{queue}", include_in_schema=False)
def queue_or_detail(
    queue: str, p: P, department_id: str | None = None, priority: str | None = None,
    status: str | None = None, unmapped_only: bool = False, search: str = Query("", max_length=100),
    limit: int = Query(100, ge=1, le=200), sort: Literal["newest", "deadline"] | None = None,
    review_summary: bool = False, offset: int = Query(0, ge=0),
):
    desk.central(p)
    with _connect() as db:
        if queue not in _QUEUE_SCOPES:
            if review_summary and not p.can_review_protected_cases:
                i = desk.incident(db, queue)
                if desk.protected(db, i):
                    safe = db.execute("SELECT * FROM (" + _INCIDENTS + ") q WHERE incident_id=%s",
                                      (i["incident_id"],)).fetchone()
                    return {"incident": protected_summary(safe), "members": [], "attachments": [],
                            "precedents": [], "orders": [], "audit": [], "restricted_review": True}
            i = desk.central_incident(db, queue, p)
            return detail(db, i)
        filters = [_QUEUE_SCOPES[queue], "(%s OR NOT protected)"]
        params = [p.can_review_protected_cases or queue in {"human-queue", "sensitive-disputes"}]
        for column, value in (("department_id", department_id), ("priority", priority), ("status", status)):
            if value:
                filters.append(f"{column}=%s")
                params.append(value)
        if unmapped_only:
            filters.append("unmapped")
        needle = search.strip().lstrip("#").strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        if needle:
            filters.append("""(incident_code ILIKE %s OR EXISTS (
                SELECT 1 FROM grievances g LEFT JOIN talukas t ON t.taluka_id=g.taluka_id
                WHERE g.incident_id=queue.incident_id AND NOT g.is_historical
                  AND (g.grievance_id ILIKE %s OR t.taluka_name ILIKE %s
                       OR g.broad_location_locality ILIKE %s OR g.nearby_landmark ILIKE %s)
            ))""")
            if not p.can_review_protected_cases:
                filters[-1] = """(incident_code ILIKE %s OR EXISTS (
                    SELECT 1 FROM grievances g WHERE g.incident_id=queue.incident_id
                    AND NOT g.is_historical AND g.grievance_id ILIKE %s))"""
                params.extend([f"%{needle}%"] * 2)
            else:
                params.extend([f"%{needle}%"] * 5)
        order = "latest_submitted_at DESC NULLS LAST,incident_code DESC"
        if sort == "deadline" or (sort is None and queue == "sla-watchlist"):
            order = "sla_deadline NULLS LAST," + order
        filtered = " FROM (" + _INCIDENTS + ") queue WHERE " + " AND ".join(filters)
        summary = db.execute(
            """SELECT count(*) AS total,
               min(sla_deadline) FILTER (WHERE status NOT IN ('RESOLVED','RESOLVED_PENDING_ACK','CLOSED')) AS next_due,
               count(*) FILTER (WHERE status NOT IN ('RESOLVED','RESOLVED_PENDING_ACK','CLOSED') AND sla_deadline<now()) AS overdue,
               count(*) FILTER (WHERE sla_risk='BREACHED') AS breached,
               count(*) FILTER (WHERE sla_risk='CRITICAL') AS critical,
               count(*) FILTER (WHERE sla_risk='HIGH_RISK') AS high_risk,
               count(*) FILTER (WHERE sla_risk='WATCH') AS watch""" + filtered, params,
        ).fetchone()
        rows = db.execute(
            "SELECT *" + filtered + " ORDER BY " + order + " LIMIT %s OFFSET %s",
            (*params, limit, offset),
        ).fetchall()
        for row in rows:
            if queue == "ai-handled":
                row["audit"] = audit_items(db, row["incident_id"], ai_only=True)
                row["gate_checks"] = db.execute(
                    """SELECT intake_confidence,routing_reason_code,precedent_ids
                       FROM grievances WHERE incident_id=%s AND NOT is_historical ORDER BY grievance_id""",
                    (row["incident_id"],),
                ).fetchall()
            if queue == "joint-orders":
                row["work_orders"] = desk.work_orders(db, row["incident_id"], row["work_round"])
        return {"incidents": [protected_summary(row) if row["protected"] and not p.can_review_protected_cases
                              else row for row in rows], **summary}


def protected_summary(row):
    fields = ("incident_code", "status", "sla_deadline", "remaining_hours", "sla_risk", "receipts",
              "protected", "disputed", "routing_lane", "priority", "latest_submitted_at", "handoff_stage",
              "handoff_since", "handoff_delayed")
    return {**{key: row[key] for key in fields}, "category": "Protected complaint"}


def audit_items(db, incident_id, *, ai_only=False):
    return db.execute(
        """SELECT actor,actor_type,action,reason_code,metadata,created_at
           FROM audit_logs WHERE (incident_id=%s OR grievance_id IN
               (SELECT grievance_id FROM grievances WHERE incident_id=%s)
               OR draft_id IN (SELECT draft_id FROM grievances WHERE incident_id=%s))
              AND (%s=false OR actor='AI_SYSTEM') ORDER BY created_at,id""",
        (incident_id, incident_id, incident_id, ai_only),
    ).fetchall()


def detail(db, i, *, order=None):
    iid = i["incident_id"]
    redacted = bool(order and order["is_redacted"])
    row = db.execute("SELECT * FROM (" + _INCIDENTS + ") q WHERE incident_id=%s", (iid,)).fetchone()
    members = db.execute(
        """SELECT grievance_id, status, scrubbed_summary, category_id, latitude, longitude, address,
                  nearby_landmark, detected_language, intake_confidence, precedent_ids, dispute_reason,
                  cluster_decision, best_active_cosine, threshold_used,
                  (SELECT candidate.incident_code FROM incidents candidate
                   WHERE candidate.incident_id::text=g.candidate_incident_id
                     AND NOT candidate.is_private_isolated
                     AND NOT EXISTS (SELECT 1 FROM grievances cm WHERE cm.incident_id=candidate.incident_id
                                     AND (cm.sensitive OR cm.identity_hiding))) AS candidate_code,
                  disputed_at, anon_relay_token, routing_reason_code, langfuse_trace_url,
                  ext_metadata->>'clean_summary' AS ai_draft
           FROM grievances g WHERE incident_id=%s AND NOT is_historical ORDER BY submitted_at""", (iid,),
    ).fetchall() if not redacted else []
    attachments = db.execute(
        """SELECT a.id,a.grievance_id,a.work_order_id,a.kind,a.caption,a.uploaded_at,a.mime_type
           FROM grievance_attachments a WHERE
             ((a.kind='citizen' AND a.grievance_id IN (SELECT grievance_id FROM grievances WHERE incident_id=%s))
              OR (a.kind='resolution_proof' AND a.incident_id=%s)) ORDER BY a.uploaded_at""", (iid,iid),
    ).fetchall() if not redacted else []
    if order:
        attachments = [a for a in attachments if a["kind"]=="citizen" or a["work_order_id"]==order["id"]]
        if redacted:
            attachments = db.execute(
                """SELECT id,kind,caption,uploaded_at,mime_type FROM grievance_attachments
                   WHERE work_order_id=%s ORDER BY uploaded_at""", (order["id"],),
            ).fetchall()
    pids = list({gid for m in members for gid in m["precedent_ids"]})
    precedents = db.execute(
        """SELECT grievance_id,scrubbed_summary,resolution_text FROM grievances
           WHERE grievance_id=ANY(%s) AND status IN ('RESOLVED','CLOSED')
             AND category_id NOT IN (SELECT category_id FROM category_master WHERE sensitive OR identity_hiding)
               AND NOT sensitive AND NOT identity_hiding AND NOT precedent_excluded""", (pids,),
    ).fetchall() if pids else []
    if redacted:
        row = {k:row[k] for k in ("incident_code","status","taluka_id","sla_deadline","remaining_hours","sla_risk","disputed")}
        row["receipts"] = db.execute(
            "SELECT grievance_id,status FROM grievances WHERE incident_id=%s AND NOT is_historical", (iid,),
        ).fetchall()
    orders = [order] if order else desk.work_orders(db, iid, i["work_round"])
    audits = [] if order else audit_items(db, iid)
    prior_orders = [] if order else desk.previous_orders(db, i)
    return_event = next((
        event for event in reversed(audits)
        if event["action"] == "officer.incident_transfer" and event["metadata"]
        and (event["metadata"].get("returned_order_id") or (event["actor"] or "").lower().startswith("officer.d"))
    ), None)
    returned = return_event["metadata"] if return_event else {}
    returned_department = returned.get("returned_by_department_id")
    if return_event and not returned_department:
        returned_department = return_event["actor"].removeprefix("officer.").upper()
    returned_orders = [work for work in prior_orders if (
        str(work["id"]) == returned.get("returned_order_id")
        or not returned.get("returned_order_id") and work["department_id"] == returned_department
    )]
    brief = None
    if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
        for work in [*orders, *returned_orders]:
            work["dependencies"] = db.execute(
                """SELECT p.department_id,p.status FROM work_order_dependencies d
                   JOIN incident_work_orders p ON p.id=d.predecessor_id WHERE d.successor_id=%s""",
                (work["id"],),
            ).fetchall()
            if not order:
                submission = db.execute(
                    """SELECT judge_verdict FROM work_order_submissions WHERE work_order_id=%s
                       ORDER BY submission_version DESC LIMIT 1""",(work["id"],),
                ).fetchone()
                work["judge_verdict"] = submission["judge_verdict"] if submission else None
        if not order:
            memory = db.execute(
                """SELECT verification_brief FROM incident_agent_memory WHERE incident_id=%s AND work_round=%s
                   ORDER BY brief_version DESC LIMIT 1""",(iid,i["work_round"]),
            ).fetchone()
            brief = memory["verification_brief"] if memory else None
    handoff = None
    if returned_orders:
        work_ids = {work["id"] for work in returned_orders}
        handoff = {"reason": returned.get("reason"), "department_id": returned_department,
                   "orders": returned_orders,
                   "attachments": [item for item in attachments if item["work_order_id"] in work_ids]}
    from services.tools.escalation import snapshot
    escalations = {member["grievance_id"]:snapshot(db,member["grievance_id"]) for member in members} if not redacted else {}
    related = [] if order else db.execute(
        """SELECT other.incident_code, other.status, other.category_id, link.reason_code
           FROM incident_links link JOIN incidents other ON other.incident_id =
                CASE WHEN link.src_incident_id=%s THEN link.dst_incident_id ELSE link.src_incident_id END
           WHERE (link.src_incident_id=%s OR link.dst_incident_id=%s)
             AND NOT other.is_private_isolated
             AND NOT EXISTS (SELECT 1 FROM grievances g WHERE g.incident_id=other.incident_id
                             AND (g.sensitive OR g.identity_hiding))
           ORDER BY link.created_at DESC LIMIT 50""", (iid, iid, iid),
    ).fetchall()
    direct = not order and desk.can_resolve_directly(i, orders)
    suggestions = []
    if not order:
        from services.tools.agent_policy_context import effective_catalog

        categories = db.execute(
            """SELECT category_id,secondary_category_ids,broad_location_taluka,submitted_at
               FROM grievances WHERE incident_id=%s AND NOT is_historical""", (iid,),
        ).fetchall()
        effective = effective_catalog(db, categories)
        if effective is None:
            ids = {category for member in categories
                   for category in (member["category_id"], *(member["secondary_category_ids"] or []))}
            effective = db.execute(
                "SELECT responsible_department_id AS department_id FROM category_master WHERE category_id=ANY(%s)",
                (sorted(ids),),
            ).fetchall()
        suggestions = sorted({item["department_id"] for item in effective if item["department_id"] != "D020"})
    return {"incident":row,"escalations":escalations,"members":members,"attachments":attachments,"precedents":precedents,
            "orders":orders,"verification_brief":brief, "returned_work":handoff,
            "suggested_department_ids": suggestions,
            "direct_resolution":{"proof_required":desk.direct_proof_required(db, i, prior_orders)} if direct else None,
            "audit":audits, "related_incidents":related, "advisory_label":ADVISORY}



@router.patch("/api/officer/incidents/{code}/triage")
def triage(code: str, req: Triage, p: P):
    with _connect() as db:
        i = desk.central_incident(db, code, p, write=True)
        if i["status"] not in ("OPEN","IN_REVIEW","REOPENED"):
            raise HTTPException(409,"Triage is available before dispatch")
        taluka_name = None
        if req.taluka_id:
            taluka = db.execute("SELECT taluka_name FROM talukas WHERE taluka_id=%s",(req.taluka_id,)).fetchone()
            if not taluka:
                raise HTTPException(422,"Unknown taluka")
            taluka_name=taluka["taluka_name"]
        if req.category_id:
            category = db.execute("SELECT sensitive,identity_hiding FROM category_master WHERE category_id=%s",(req.category_id,)).fetchone()
            if not category:
                raise HTTPException(422,"Unknown category")
            if (category["sensitive"] or category["identity_hiding"]) and not p.can_review_protected_cases:
                raise HTTPException(403,"Protected incident access required")
        else:
            category = {"sensitive":False,"identity_hiding":False}
        db.execute(
            """UPDATE incidents SET taluka_id=COALESCE(%s,taluka_id),category_id=COALESCE(%s,category_id),
               is_private_isolated=is_private_isolated OR %s OR %s,updated_at=now() WHERE incident_id=%s""",
            (req.taluka_id,req.category_id,category["sensitive"],category["identity_hiding"],i["incident_id"]),
        )
        db.execute(
            """UPDATE grievances SET taluka_id=COALESCE(%s,taluka_id),
               broad_location_taluka=COALESCE(%s,broad_location_taluka),
               needs_location_triage=CASE WHEN %s::text IS NOT NULL THEN false ELSE needs_location_triage END,
               category_id=COALESCE(%s,category_id),priority=COALESCE(%s,priority),
               sensitive=sensitive OR %s,identity_hiding=identity_hiding OR %s,
               privacy_mode=CASE WHEN %s OR %s THEN 'MASKED_RELAY' ELSE privacy_mode END,
               anon_relay_token=CASE WHEN %s OR %s THEN COALESCE(anon_relay_token,%s) ELSE anon_relay_token END,
               updated_at=now() WHERE incident_id=%s""",
            (req.taluka_id,taluka_name,req.taluka_id,req.category_id,req.priority,category["sensitive"],
             category["identity_hiding"],category["sensitive"],category["identity_hiding"],
             category["sensitive"],category["identity_hiding"],desk.safe_alias(),i["incident_id"]),
        )
        from services.tools.policy_runtime import refresh_incident
        refresh_incident(db,i["incident_id"])
        desk.audit(db,i,p,"incident_triage",**req.model_dump(exclude_none=True))
        return {"updated":True}


@router.post("/api/officer/incidents/{code}/rerun-planner", status_code=202)
def rerun_planner(code: str, req: PlannerRetry, p: P):
    from services.tools.policy import route

    with _connect() as db:
        i = desk.central_incident(db, code, p, write=True)
        iid = i["incident_id"]
        if (os.getenv("NIVARAN_AGENT_WORKFLOW") != "1"
                or i["status"] not in {"OPEN", "IN_REVIEW"} or i["routing_lane"] != "HUMAN_QUEUE"
                or desk.protected(db, i) or i["ai_taken_over_at"]):
            raise HTTPException(409, "Only routine cases awaiting Addressal review can be sent back to Agent 1")
        members = db.execute(
            """SELECT grievance_id,status,disputed_at,dispute_count,is_compound FROM grievances
               WHERE incident_id=%s AND NOT is_historical FOR UPDATE""", (iid,),
        ).fetchall()
        if (len(members) != 1 or members[0]["status"] not in {"SUBMITTED", "IN_REVIEW"}
                or members[0]["disputed_at"] or members[0]["dispute_count"] or members[0]["is_compound"]
                or desk.work_orders(db, iid, i["work_round"])):
            raise HTTPException(409, "This case requires Addressal review or already has a work order")
        if req.department_id == "D020" or not db.execute(
            "SELECT 1 FROM department_directory WHERE department_id=%s", (req.department_id,),
        ).fetchone():
            raise HTTPException(422, "Select a service department")
        corrected = db.execute(
            """UPDATE incidents SET department_id=%s,workflow_version=workflow_version+1,
                      updated_at=now() WHERE incident_id=%s RETURNING *""", (req.department_id, iid),
        ).fetchone()
        db.execute(
            """UPDATE grievances SET responsible_department_id=%s, updated_at=now(),
                      ext_metadata=jsonb_set(coalesce(ext_metadata,'{}'::jsonb),
                                             '{addressal_planner_department}',to_jsonb(%s::text))
               WHERE grievance_id=%s""", (req.department_id, req.department_id, members[0]["grievance_id"]),
        )
        # Re-use the current policy admission checks. A blocked route rolls back the correction and retry.
        if not route(db, {**corrected, "routing_lane": "AI_LANE"}) or db.execute(
            "SELECT routing_lane FROM incidents WHERE incident_id=%s", (iid,),
        ).fetchone()["routing_lane"] != "AI_LANE":
            raise HTTPException(409, "Current policy requires information or human review")
        desk.audit(db, i, p, "incident_rerun_planner", previous_department_id=i["department_id"],
                   department_id=req.department_id, reason=scrub_text(req.reason),
                   workflow_version=corrected["workflow_version"])
        return {"lane": "AI_LANE", "department_id": req.department_id}


@router.post("/api/officer/incidents/{code}/dispatch")
def dispatch(code: str, req: Dispatch, p: P):
    with _connect() as db:
        if not p.can_review_protected_cases and req.department_id == "D020":
            desk.central(p, write=True)
            from nivaran_catalog.live_policy import current
            current(db,lock=True)
            candidate = desk.incident(db, code, lock=True)
            if desk.protected(db, candidate):
                orders = desk.add_orders(db, candidate, p, ["D020"],
                                         "Review this protected complaint through the coordination desk.",
                                         True)
                return {"orders": [{"id": order["id"], "status": order["status"],
                                    "department_id": order["department_id"]} for order in orders]}
        i=desk.central_incident(db,code,p,write=True)
        return {"orders":desk.add_orders(db,i,p,[req.department_id],req.instructions,req.is_redacted)}


@router.post("/api/officer/incidents/{code}/joint-work-order")
def joint(code: str, req: JointDispatch, p: P):
    if len(set(req.departments))!=len(req.departments) or "D020" in req.departments:
        raise HTTPException(422,"Choose distinct executing departments; D020 coordinates")
    if set(req.department_instructions) - set(req.departments):
        raise HTTPException(422, "Provide instructions only for selected departments")
    with _connect() as db:
        i=desk.central_incident(db,code,p,write=True)
        return {"orders":desk.add_orders(db,i,p,req.departments,req.instructions,False,
                                        extend_joint=True,department_instructions=req.department_instructions)}


@router.post("/api/officer/incidents/{code}/transfer")
def transfer(code: str, req: Transfer, p: P):
    with _connect() as db:
        return desk.transfer(db,desk.central_incident(db,code,p,write=True),p,req.reason,req.department_id)


@router.post("/api/officer/incidents/{code}/resolve-direct")
async def resolve_direct(
    code: str, p: P, reason: Annotated[Note, Form()], completion_note: Annotated[Note, Form()],
    file: UploadFile | None = File(None),
):
    from domain.attachment_store import MAX_BYTES, get_attachment_store, sniff_image_mime, strip_image_metadata

    desk.central(p, write=True)
    image = None
    if file is not None:
        data = await file.read(MAX_BYTES + 1)
        if not data or len(data) > MAX_BYTES:
            raise HTTPException(413, "Choose a non-empty image up to 5 MB")
        try:
            mime = sniff_image_mime(data, file.content_type)
            image = strip_image_metadata(data, mime)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    storage = None
    key = None
    attachment_id = None
    try:
        with _connect() as db:
            incident = desk.central_incident(db, code, p, write=True)
            iid = incident["incident_id"]
            if not desk.can_resolve_directly(incident, desk.work_orders(db, iid, incident["work_round"])):
                raise HTTPException(409, "Direct resolution is available during Addressal review without current work orders")
            if image is None and desk.direct_proof_required(db, incident, desk.previous_orders(db, incident)):
                raise HTTPException(409, "Upload a fresh after-repair photo before sending this resolution to the citizen")
            if image is not None:
                attachment_id = uuid4()
                storage = get_attachment_store()
                key = storage.save(f"incident-proof/{iid}", image, mime)
                db.execute(
                    """INSERT INTO grievance_attachments
                       (id,grievance_id,incident_id,storage_key,mime_type,size_bytes,kind,uploaded_by,caption)
                       SELECT %s,grievance_id,%s,%s,%s,%s,'resolution_proof',%s,'Addressal resolution proof'
                       FROM grievances WHERE incident_id=%s AND NOT is_historical ORDER BY grievance_id LIMIT 1""",
                    (attachment_id,iid,key,mime,len(image),p.username,iid),
                )
            return desk.send_for_confirmation(
                db, incident, p, completion_note, "incident_direct_resolution",
                reason=scrub_text(reason), attachment_id=str(attachment_id) if attachment_id else None,
            )
    except Exception:
        if key is not None and storage is not None:
            storage.delete(key)
        raise


@router.post("/api/officer/incidents/{code}/approve-resolve")
def approve(code: str, req: Complete, p: P):
    with _connect() as db:
        return desk.approve(db,desk.central_incident(db,code,p,write=True),p,req.completion_note)


@router.post("/api/officer/incidents/{code}/reopen-resolution")
def reopen_resolution(code: str, req: Reason, p: P):
    with _connect() as db:
        row = desk.central_incident(db, code, p, write=True)
        return desk.reopen_resolution(db, row, p, req.reason)


@router.post("/api/officer/incidents/{code}/related-incidents")
def link_related(code: str, req: RelatedIncident, p: P):
    desk.central(p, write=True)
    if not code.startswith("INC-") or code == req.incident_code:
        raise HTTPException(422, "Choose a different incident")
    with _connect() as db:
        # Lock in the same order for both directions to serialize duplicate requests.
        rows = {key: desk.incident(db, key, lock=True) for key in sorted((code, req.incident_code))}
        source, target = rows[code], rows[req.incident_code]
        if any(desk.protected(db, row) or row["provisional"] for row in rows.values()):
            raise HTTPException(409, "Only filed, unprotected incidents can be linked")
        if source["category_id"] != target["category_id"] or source["taluka_id"] != target["taluka_id"]:
            raise HTTPException(422, "Related incidents must have the same category and taluka")
        left, right = (row["incident_id"] for row in rows.values())
        existing = db.execute(
            """SELECT link_id,reason_code FROM incident_links WHERE link_type='CANDIDATE_RELATED'
               AND ((src_incident_id=%s AND dst_incident_id=%s) OR (src_incident_id=%s AND dst_incident_id=%s))
               FOR UPDATE""", (left, right, right, left),
        ).fetchall()
        if not any(link["reason_code"] == "ADDRESSAL_CONFIRMED_RELATED" for link in existing):
            if existing:
                db.execute(
                    "UPDATE incident_links SET reason_code='ADDRESSAL_CONFIRMED_RELATED' WHERE link_id=ANY(%s::uuid[])",
                    ([link["link_id"] for link in existing],),
                )
            else:
                db.execute(
                    """INSERT INTO incident_links (src_incident_id,dst_incident_id,link_type,reason_code)
                       VALUES (%s,%s,'CANDIDATE_RELATED','ADDRESSAL_CONFIRMED_RELATED')""", (left,right),
                )
            desk.audit(db, source, p, "incident_related_link",
                       related_incident=req.incident_code, reason=scrub_text(req.reason))
            desk.audit(db, target, p, "incident_related_link",
                       related_incident=code, reason=scrub_text(req.reason))
        return {"incident_code": code, "related_incident": req.incident_code}


@router.post("/api/officer/incidents/{code}/split-grievance")
def split(code: str, req: Split, p: P):
    with _connect() as db:
        i=desk.central_incident(db,code,p,write=True)
        if i["status"] not in ("OPEN","IN_REVIEW","REOPENED") or i["member_count"]<2:
            raise HTTPException(409,"Split a member before dispatch from a multi-member incident")
        member=db.execute("SELECT grievance_id FROM grievances WHERE incident_id=%s AND grievance_id=%s FOR UPDATE",
                          (i["incident_id"],req.grievance_id)).fetchone()
        if not member:
            raise HTTPException(404,"No such member")
        result=desk.split_member(db,i,member)
        desk.audit(db,i,p,"incident_split",reason=scrub_text(req.reason),grievance_id=req.grievance_id,
                   new_incident_code=result["incident_code"])
        return result


@router.post("/api/officer/incidents/{code}/takeover")
def takeover(code: str, req: Reason, p: P):
    with _connect() as db:
        i=desk.central_incident(db,code,p,write=True)
        if i["routing_lane"]!="AI_LANE" or i["status"] in ("CLOSED","RESOLVED","RESOLVED_PENDING_ACK"):
            raise HTTPException(409,"Only an open AI incident can be taken over")
        orders = desk.work_orders(db,i["incident_id"],i["work_round"])
        status = "WAITING_ON_DEPT" if orders else "IN_REVIEW"
        if orders and all(w["status"] in ("PENDING_VERIFICATION","WORK_COMPLETED","VERIFIED_PASS","WAIVED") for w in orders):
            status = "READY_FOR_CENTRAL_APPROVAL"
        db.execute("""UPDATE incidents SET routing_lane='HUMAN_QUEUE',status=%s,ai_taken_over_at=now(),
                   ai_taken_over_by=%s,updated_at=now() WHERE incident_id=%s""",(status,p.username,i["incident_id"]))
        if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
            db.execute(
                """UPDATE incident_work_orders w SET status='WORK_COMPLETED',completion_note=s.completion_note,updated_at=now()
               FROM work_order_submissions s WHERE w.incident_id=%s AND w.work_round=%s
                 AND w.status='PENDING_VERIFICATION' AND s.work_order_id=w.id
                 AND s.submission_version=w.submission_version""",(i["incident_id"],i["work_round"]),
            )
        db.execute("""UPDATE grievances SET routing_lane='HUMAN_QUEUE',routing_reason_code='CENTRAL_TAKEOVER',
                   solver_path='HUMAN',human_review=true WHERE incident_id=%s""",(i["incident_id"],))
        desk.audit(db,i,p,"incident_takeover",reason=scrub_text(req.reason))
        return {"lane":"HUMAN_QUEUE"}


@router.post("/api/officer/incidents/{code}/sla-reminder")
def reminder(code: str, p: P):
    with _connect() as db:
        i=desk.central_incident(db,code,p,write=True)
        if i["status"] in ("RESOLVED","RESOLVED_PENDING_ACK","CLOSED"):
            raise HTTPException(409,"The incident is no longer active")
        desk.audit(db,i,p,"sla_reminder",department_id=i["department_id"],work_round=i["work_round"])
        return {"recorded":True}


@router.post("/api/officer/incidents/{code}/retry-handoff")
def retry_handoff(code: str, req: Reason, p: P):
    with _connect() as db:
        incident = desk.central_incident(db, code, p, write=True)
        projection = db.execute(
            "SELECT handoff_stage,handoff_delayed FROM (" + _INCIDENTS + ") q WHERE q.incident_id=%s",
            (incident["incident_id"],),
        ).fetchone()
        if not projection["handoff_delayed"]:
            raise HTTPException(409, "This handoff is still within its processing window")
        stage = projection["handoff_stage"]
        jobs = db.execute(
            """WITH jobs AS (
                   SELECT e.event_id FROM outbox_events e
                   WHERE (e.status='FAILED' OR (e.status='PENDING' AND e.next_attempt_at>now())
                          OR (%(stage)s='ROUTING' AND
                              ((e.event_type='ROUTE_READY' AND e.relayed_at<=now()-interval '5 minutes')
                               OR (e.event_type='grievance.submitted' AND e.status='SENT'
                                   AND e.sent_at<=now()-interval '5 minutes'
                                   AND NOT EXISTS (SELECT 1 FROM outbox_events next_job
                                       WHERE next_job.aggregate_id=e.aggregate_id AND next_job.event_type='ROUTE_READY')))))
                     AND (e.claim_until IS NULL OR e.claim_until<=now())
                     AND (
                         (%(stage)s='ROUTING' AND e.event_type IN ('grievance.submitted','ROUTE_READY')
                           AND EXISTS (SELECT 1 FROM grievances g WHERE g.grievance_id=e.aggregate_id
                                       AND g.incident_id=%(iid)s AND NOT g.is_historical))
                         OR (e.aggregate_id=%(iid)s::text AND e.payload->>'work_round'=%(round)s::text
                           AND e.payload->>'workflow_version'=%(version)s::text AND
                           ((%(stage)s='PLANNING' AND e.event_type='INCIDENT_PLANNER_REQUESTED')
                            OR (%(stage)s='VERIFICATION' AND e.event_type='WORK_ORDER_SUBMITTED'
                              AND EXISTS (SELECT 1 FROM incident_work_orders w WHERE w.incident_id=%(iid)s
                                  AND w.id::text=e.payload->>'work_order_id' AND w.work_round=%(round)s
                                  AND w.submission_version::text=e.payload->>'submission_version'
                                  AND w.status='PENDING_VERIFICATION'))))
                     )
                   FOR UPDATE OF e SKIP LOCKED
               )
               UPDATE outbox_events e SET status='PENDING',next_attempt_at=now(),retry_count=0,
                   claim_until=NULL,claim_token=NULL,relayed_at=NULL,sent_at=NULL
               FROM jobs WHERE e.event_id=jobs.event_id RETURNING e.event_id""",
            {"stage": stage, "iid": incident["incident_id"], "round": incident["work_round"],
             "version": incident["workflow_version"]},
        ).fetchall()
        if not jobs:
            raise HTTPException(409, "No delayed, retryable job was found. Active or ready jobs can run normally.")
        desk.audit(db, incident, p, "incident_retry_handoff", stage=stage,
                   reason=scrub_text(req.reason), jobs=len(jobs))
        return {"retried": len(jobs)}


@router.post("/api/officer/incidents/{code}/review-delayed-verification")
def review_delayed_verification(code: str, req: Reason, p: P):
    with _connect() as db:
        incident = desk.central_incident(db, code, p, write=True)
        if incident["status"] not in ("WAITING_ON_DEPT", "PARTIALLY_RESOLVED"):
            raise HTTPException(409, "This incident no longer has an active verification handoff")
        iid, work_round = incident["incident_id"], incident["work_round"]
        orders = db.execute(
            """UPDATE incident_work_orders w
               SET status='WORK_COMPLETED',completion_note=s.completion_note,updated_at=now()
               FROM work_order_submissions s
               WHERE w.incident_id=%s AND w.work_round=%s AND w.status='PENDING_VERIFICATION'
                 AND w.updated_at <= now()-interval '5 minutes' AND s.work_order_id=w.id
                 AND s.submission_version=w.submission_version
               RETURNING w.id""", (iid, work_round),
        ).fetchall()
        if not orders:
            raise HTTPException(409, "No current submission is overdue for verification")
        if all(order["status"] in ("WORK_COMPLETED", "VERIFIED_PASS", "WAIVED")
               for order in desk.work_orders(db, iid, work_round)):
            desk.mark_ready_for_approval(db, iid)
        desk.audit(db, incident, p, "incident_review_delayed_verification",
                   reason=scrub_text(req.reason), orders=[str(order["id"]) for order in orders])
        return {"available_for_human_review": len(orders)}


@router.get("/api/officer/department/work-orders")
def inbox(
    p: P, filter: OrderFilter="all", limit: int=Query(100,ge=1,le=200),
    status: str | None = None, search: str = Query("", max_length=100),
    sort: Literal["newest", "deadline"] | None = None, offset: int = Query(0, ge=0),
):
    desk.department(p)
    filters=[{
        "all":"true","disputed":"disputed","sla_at_risk":"due_at <= now()+interval '48 hours' AND status NOT IN ('WORK_COMPLETED','WAIVED')",
        "in_progress":"status IN ('IN_PROGRESS','PARTIALLY_RESOLVED')","completed":"status='WORK_COMPLETED'",
    }[filter]]
    params = [p.department_id,p.taluka_scope,p.taluka_scope]
    if status:
        filters.append("status::text=%s")
        params.append(status)
    needle = search.strip().lstrip("#").strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    if needle:
        filters.append("""(incident_code ILIKE %s OR EXISTS (
            SELECT 1 FROM unnest(q.grievance_ids) AS reference(grievance_id)
            WHERE reference.grievance_id ILIKE %s
        ))""")
        params.extend([f"%{needle}%"] * 2)
    order = "COALESCE(latest_submitted_at,created_at) DESC,id DESC"
    if sort == "deadline" or (sort is None and filter == "sla_at_risk"):
        order = "due_at NULLS LAST," + order
    filtered = (
            """ FROM (
                SELECT w.*, i.incident_code,
                CASE WHEN w.is_redacted OR i.is_private_isolated OR EXISTS (
                    SELECT 1 FROM grievances member JOIN category_master category USING(category_id)
                    WHERE member.incident_id=i.incident_id AND NOT member.is_historical
                      AND (member.identity_hiding OR member.sensitive OR category.identity_hiding
                           OR category.sensitive OR member.anon_relay_token IS NOT NULL)
                ) THEN ARRAY[]::varchar[] ELSE ARRAY(
                    SELECT g.grievance_id FROM grievances g
                    WHERE g.incident_id=i.incident_id AND NOT g.is_historical
                    ORDER BY g.submitted_at DESC,g.grievance_id DESC
                ) END AS grievance_ids,
                (SELECT max(g.submitted_at) FROM grievances g
                 WHERE g.incident_id=i.incident_id AND NOT g.is_historical) AS latest_submitted_at,
                (SELECT max(a.created_at) FROM audit_logs a WHERE a.incident_id=i.incident_id
                 AND a.action='officer.sla_reminder' AND a.metadata->>'work_round'=w.work_round::text) AS sla_reminded_at,
                EXISTS(SELECT 1 FROM grievances g WHERE g.incident_id=i.incident_id AND g.disputed_at IS NOT NULL) AS disputed,
                CASE WHEN NOT w.is_redacted THEN (
                    SELECT g.dispute_reason FROM grievances g WHERE g.incident_id=i.incident_id
                    ORDER BY g.disputed_at DESC NULLS LAST LIMIT 1) END AS dispute_reason
                FROM incident_work_orders w JOIN incidents i USING (incident_id)
                WHERE w.department_id=%s AND (%s::text IS NULL OR w.taluka_id=%s)
                   AND w.work_round=i.work_round AND w.status<>'RETURNED'
            ) q WHERE """+" AND ".join(filters)
    )
    with _connect() as db:
        summary = db.execute(
            """SELECT count(*) AS total,
               count(*) FILTER (WHERE status='ASSIGNED') AS assigned,
               count(*) FILTER (WHERE status IN ('IN_PROGRESS','PARTIALLY_RESOLVED','REVISION_REQUESTED')) AS in_progress,
               count(*) FILTER (WHERE disputed) AS disputed,
               min(due_at) FILTER (WHERE status NOT IN ('VERIFIED_PASS','WAIVED','WORK_COMPLETED')) AS next_due,
               count(*) FILTER (WHERE status NOT IN ('VERIFIED_PASS','WAIVED','WORK_COMPLETED') AND due_at<now()) AS overdue"""
            + filtered, params,
        ).fetchone()
        rows = db.execute("SELECT *" + filtered + " ORDER BY " + order + " LIMIT %s OFFSET %s",
                          (*params,limit,offset)).fetchall()
    return {"orders": rows, **summary}


@router.get("/api/officer/department/judge-revisions")
def judge_revisions(p: P, response: Response, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    desk.department(p)
    response.headers["Cache-Control"] = "private, no-store"
    # The current submission is the durable source of this actionable alert.
    with _connect() as db:
        rows = db.execute(
            """SELECT w.id AS work_order_id, i.incident_code, count(*) OVER () AS total
               FROM incident_work_orders w JOIN incidents i USING (incident_id)
               JOIN work_order_submissions s ON s.work_order_id=w.id
                    AND s.submission_version=w.submission_version
               WHERE w.department_id=%s AND (%s::text IS NULL OR w.taluka_id=%s)
                 AND w.work_round=i.work_round AND w.superseded_by IS NULL
                 AND w.status='REVISION_REQUESTED' AND s.reason_code='REVISION_REQUESTED'
               ORDER BY w.updated_at DESC,w.id DESC LIMIT %s OFFSET %s""",
            (p.department_id, p.taluka_scope, p.taluka_scope, limit, offset),
        ).fetchall()
    total = rows[0]["total"] if rows else offset
    for row in rows:
        row.pop("total")
    return {"revisions": rows, "total": total}


@router.get("/api/officer/work-orders/{order_id}")
def work_detail(order_id: UUID, p: P, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    with _connect() as db:
        w=desk.order(db,order_id,p)
        i=desk.incident(db,w["incident_code"])
        projection = {**w,"is_redacted":w["is_redacted"] or (desk.protected(db,i) and not p.can_review_protected_cases)}
        context = proof_context(db, w["incident_id"], w)
        projection["proof_required"] = requires_proof(context)
        projection["proof_ready"] = bool(available_proof(db, order_id, context["disputed_at"]))
        if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
            memory = verification_brief(db, w["incident_id"], w["work_round"])
            brief = memory["verification_brief"] if memory else None
            checklist = brief["department_checklists"].get(w["department_id"], []) if brief else []
            projection["checklist"] = [
                item if projection["proof_required"] else {**item, "evidence_kind": "DOCUMENTED"}
                for item in checklist
            ]
            projection["brief_version"] = memory["brief_version"] if memory else None
            verdict = db.execute(
                """SELECT judge_verdict,completion_note AS submitted_note FROM work_order_submissions WHERE work_order_id=%s
                   AND submission_version=%s""",(order_id,w["submission_version"]),
            ).fetchone()
            projection["judge_verdict"] = verdict["judge_verdict"] if verdict else None
            projection["submitted_note"] = verdict["submitted_note"] if verdict else None
            rejected = db.execute(
                """SELECT evidence FROM work_order_submissions
                   WHERE work_order_id=%s AND reason_code='REVISION_REQUESTED'""",
                (order_id,),
            ).fetchall()
            projection["rejected_proof_ids"] = sorted({
                item["id"] if isinstance(item, dict) else item
                for submission in rejected for item in submission["evidence"]
            })
            projection["sla_alerts"] = db.execute(
                """SELECT tier,rule,created_at FROM sla_alert_log WHERE work_order_id=%s
                   AND audience_key=%s AND deadline_version=%s ORDER BY created_at DESC LIMIT 3""",
                (order_id,p.department_id,w["due_at"]),
            ).fetchall()
        result = detail(db,i,order=projection)
        result["citizen_contacts"] = order_contacts(db, order_id, p)
        return result


def transition(db, w, p, state, column, note, allowed):
    if w["status"] not in allowed:
        raise HTTPException(409,"Work order cannot transition from its current state")
    if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1" and state == "IN_PROGRESS":
        if db.execute(
            """SELECT 1 FROM work_order_dependencies d JOIN incident_work_orders predecessor
               ON predecessor.id=d.predecessor_id WHERE d.successor_id=%s
               AND predecessor.status NOT IN ('VERIFIED_PASS','WORK_COMPLETED','WAIVED')""",(w["id"],),
        ).fetchone():
            raise HTTPException(409,"A prerequisite department has outstanding work")
    db.execute(f"UPDATE incident_work_orders SET status=%s,{column}=%s,updated_at=now() WHERE id=%s",
               (state,scrub_text(note) if note else None,w["id"]))
    desk.audit(db,w,p,"work_order_"+state.lower(),work_order_id=str(w["id"]))
    return {"status":state}


@router.post("/api/officer/work-orders/{order_id}/accept")
def accept(order_id: UUID, req: Accept, p: P):
    with _connect() as db:
        return transition(db,desk.order(db,order_id,p,lock=True),p,"IN_PROGRESS","assigned_crew_note",req.assigned_crew_note,{"ASSIGNED"})


@router.post("/api/officer/work-orders/{order_id}/interim-relief")
def interim(order_id: UUID, req: Interim, p: P):
    with _connect() as db:
        return transition(db,desk.order(db,order_id,p,lock=True),p,"PARTIALLY_RESOLVED","interim_relief_note",
                          req.interim_relief_note,{"IN_PROGRESS","PARTIALLY_RESOLVED"})


@router.post("/api/officer/work-orders/{order_id}/atr-proof")
async def proof(order_id: UUID, p: P, file: UploadFile=File(...), caption: str|None=Form(None)):
    from domain.attachment_store import MAX_BYTES,get_attachment_store,sniff_image_mime,strip_image_metadata
    desk.department(p)
    data=await file.read(MAX_BYTES+1)
    if not data or len(data)>MAX_BYTES:
        raise HTTPException(413,"Choose a non-empty image up to 5 MB")
    try:
        mime=sniff_image_mime(data,file.content_type)
        data=strip_image_metadata(data,mime)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    hashes = None
    if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
        from agents.judge.evidence import fingerprints
        try:
            hashes = fingerprints(data)
        except (OSError, ValueError) as exc:
            raise HTTPException(415,"Upload a readable photo") from exc
    storage=get_attachment_store()
    key=None
    try:
        with _connect() as db:
            w=desk.order(db,order_id,p,lock=True)
            if w["status"] not in ("ASSIGNED","IN_PROGRESS","PARTIALLY_RESOLVED","REVISION_REQUESTED"):
                raise HTTPException(409,"Work order no longer accepts proof")
            aid=uuid4()
            key=storage.save(f"incident-proof/{w['incident_id']}",data,mime)
            db.execute(
                """INSERT INTO grievance_attachments
                   (id,draft_id,grievance_id,incident_id,work_order_id,storage_key,mime_type,size_bytes,kind,uploaded_by,caption)
                   SELECT %s,NULL,grievance_id,%s,%s,%s,%s,%s,'resolution_proof',%s,%s
                   FROM grievances WHERE incident_id=%s AND NOT is_historical ORDER BY grievance_id LIMIT 1""",
                (aid,w["incident_id"],order_id,key,mime,len(data),p.username,scrub_text((caption or "")[:300]),w["incident_id"]),
            )
            if hashes:
                db.execute("UPDATE grievance_attachments SET image_sha256=%s,normalized_pixel_sha256=%s WHERE id=%s",
                           (*hashes,aid))
            desk.audit(db,w,p,"atr_proof_uploaded",work_order_id=str(order_id),attachment_id=str(aid))
    except Exception:
        if key:
            storage.delete(key)
        raise
    return {"attachment_id":aid,"preview_url":f"/api/attachments/{aid}"}


@router.post("/api/officer/work-orders/{order_id}/complete")
def complete(order_id: UUID, req: Complete, p: P):
    with _connect() as db:
        w=desk.order(db,order_id,p,lock=True)
        if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
            from services.tools.submissions import submit

            return submit(db,w,req.completion_note,answers=req.answers,brief_version=req.brief_version)
        if not req.completion_note or req.answers is not None:
            raise HTTPException(422, "Enter a completion note.")
        context = proof_context(db, w["incident_id"], w)
        if requires_proof(context) and not available_proof(db, order_id, context["disputed_at"]):
            raise HTTPException(409,"Upload fresh After-Repair proof for this work order")
        result=transition(db,w,p,"WORK_COMPLETED","completion_note",req.completion_note,{"IN_PROGRESS","PARTIALLY_RESOLVED"})
        db.execute("UPDATE incident_work_orders SET completed_at=now() WHERE id=%s",(order_id,))
        if all(x["status"] in ("WORK_COMPLETED","WAIVED") for x in desk.work_orders(db,w["incident_id"],w["work_round"])):
            db.execute("UPDATE incidents SET status='WORK_COMPLETED',updated_at=now() WHERE incident_id=%s",(w["incident_id"],))
        return result


@router.post("/api/officer/work-orders/{order_id}/return")
def return_order(order_id: UUID, req: Reason, p: P):
    with _connect() as db:
        w=desk.order(db,order_id,p,lock=True)
        if w["status"] not in ("ASSIGNED","IN_PROGRESS","PARTIALLY_RESOLVED","REVISION_REQUESTED"):
            raise HTTPException(409,"Completed or waived work cannot be returned")
        return desk.transfer(db,desk.incident(db,w["incident_code"],lock=True),p,req.reason,returned_order=w)


@router.post("/api/officer/work-orders/{order_id}/waive")
def waive(order_id: UUID, req: Reason, p: P):
    desk.central(p,write=True)
    with _connect() as db:
        record=db.execute(
            "SELECT i.incident_code FROM incident_work_orders w JOIN incidents i USING(incident_id) WHERE w.id=%s",
            (order_id,),
        ).fetchone()
        if not record:
            raise HTTPException(404,"Work order not found")
        i=desk.central_incident(db,record["incident_code"],p,write=True)
        w=next((o for o in desk.work_orders(db,i["incident_id"],i["work_round"]) if o["id"]==order_id),None)
        if not w or not w["joint_work_order_id"] or i["status"]!="WAITING_ON_DEPT":
            raise HTTPException(409,"Waive a current joint sub-task before approval")
        result = transition(db,w,p,"WAIVED","waive_reason",req.reason,{"ASSIGNED","IN_PROGRESS","PARTIALLY_RESOLVED","REVISION_REQUESTED"})
        orders = desk.work_orders(db, i["incident_id"], i["work_round"])
        if all(order["status"] in ("WORK_COMPLETED", "VERIFIED_PASS", "WAIVED") for order in orders):
            desk.mark_ready_for_approval(db, i["incident_id"])
        return result


def thread_scope(db, code, principal, work_order_id):
    if principal.is_super_admin or principal.is_resolving_officer:
        row = desk.central_incident(db,code,principal)
        if work_order_id is not None and not db.execute(
            "SELECT 1 FROM incident_work_orders WHERE id=%s AND incident_id=%s AND work_round=%s",
            (work_order_id, row["incident_id"], row["work_round"]),
        ).fetchone():
            raise HTTPException(403,"Work order is not active on this incident")
        return row
    if work_order_id is None:
        raise HTTPException(403,"Provide your assigned work order")
    w=desk.order(db,work_order_id,principal)
    if w["incident_code"]!=code:
        raise HTTPException(403,"Work order is assigned to another incident")
    return desk.incident(db,code)


@router.get("/api/officer/incidents/{code}/pin-address")
def pin_address(code: str, p: P, response: Response, work_order_id: UUID | None = None):
    """Readable address for the incident's first GPS-only report. Not stored."""
    from domain.google_geocoding import describe_pin

    response.headers["Cache-Control"] = "no-store"
    with _connect() as db:
        i = thread_scope(db, code, p, work_order_id)
        hidden = desk.protected(db, i) or bool(
            work_order_id and not (p.is_super_admin or p.is_resolving_officer)
            and desk.order(db, work_order_id, p)["is_redacted"]
        )
        record = None if hidden else db.execute(
            """SELECT latitude,longitude,address,sensitive,identity_hiding,privacy_mode FROM grievances
               WHERE incident_id=%s AND NOT is_historical ORDER BY submitted_at LIMIT 1""", (i["incident_id"],),
        ).fetchone()
    return {"address": describe_pin(dict(record)) if record else None, "source": "Google Maps"}


@router.get("/api/officer/incidents/{code}/messages")
def messages(code: str, p: P, work_order_id: UUID|None=None):
    with _connect() as db:
        i=thread_scope(db,code,p,work_order_id)
        return {"messages":db.execute(
            """SELECT grievance_id,sender_role,relay_alias,body,created_at FROM incident_messages
               WHERE incident_id=%s AND (%s::uuid IS NULL OR work_order_id=%s) ORDER BY created_at""",
            (i["incident_id"],work_order_id,work_order_id),
        ).fetchall()}


@router.post("/api/officer/incidents/{code}/messages")
def send_message(code: str, req: Message, p: P):
    from guards.officer_auth import require_officer_write
    require_officer_write(p)
    with _connect() as db:
        i=thread_scope(db,code,p,req.work_order_id)
        member=db.execute("SELECT anon_relay_token FROM grievances WHERE incident_id=%s AND grievance_id=%s",
                          (i["incident_id"],req.grievance_id)).fetchone()
        if not member:
            raise HTTPException(404,"No such grievance in this incident")
        alias=member["anon_relay_token"] or desk.safe_alias()
        db.execute(
            """INSERT INTO incident_messages(incident_id,grievance_id,work_order_id,sender_role,relay_alias,body)
               VALUES (%s,%s,%s,'HUMAN_OFFICER',%s,%s)""",
            (i["incident_id"],req.grievance_id,req.work_order_id,alias,scrub_text(req.body)),
        )
        return {"sent":True}


def citizen_thread(request, gid, receipt):
    repo=get_repo()
    g=repo.get_grievance(gid)
    citizen=optional_citizen(request)
    if g is None or not ((citizen and citizen.citizen_id==g.citizen_id) or (receipt and repo.verify_receipt(gid,receipt))):
        raise HTTPException(403,"Case owner or private receipt required")
    return g


@router.get("/api/grievances/{gid}/messages")
def citizen_messages(gid: str, request: Request, receipt_token: Annotated[str|None, Query(include_in_schema=False)]=None):
    citizen_thread(request,gid,request.headers.get("X-Case-Receipt") or receipt_token)
    with _connect() as db:
        return {"messages":db.execute(
            """SELECT id,sender_role,relay_alias,body,created_at FROM incident_messages
               WHERE grievance_id=%s ORDER BY created_at""",(gid,),
        ).fetchall()}


@router.post("/api/grievances/{gid}/messages")
def citizen_reply(gid: str, req: CitizenMessage, request: Request):
    citizen_thread(request,gid,req.receipt_token)
    with _connect() as db:
        thread=db.execute(
            """SELECT m.incident_id,m.work_order_id,m.relay_alias FROM incident_messages m
               JOIN grievances g ON g.grievance_id=m.grievance_id AND g.incident_id=m.incident_id
               JOIN incidents i ON i.incident_id=m.incident_id
               LEFT JOIN incident_work_orders w ON w.id=m.work_order_id
               WHERE m.grievance_id=%s AND m.sender_role='HUMAN_OFFICER'
                 AND (m.work_order_id IS NULL OR (w.work_round=i.work_round AND w.status<>'RETURNED'))
               ORDER BY m.created_at DESC LIMIT 1""",(gid,),
        ).fetchone()
        if not thread:
            raise HTTPException(409,"No clarification has been requested")
        db.execute(
            """INSERT INTO incident_messages(incident_id,grievance_id,work_order_id,sender_role,relay_alias,body)
               VALUES (%s,%s,%s,'CITIZEN',%s,%s)""",
            (thread["incident_id"],gid,thread["work_order_id"],thread["relay_alias"],scrub_text(req.body)),
        )
        return {"sent":True}


class ReassignTask(BaseModel):
    department_id: str = Field(pattern=r'^D[0-9]{3}$')
    reason: str = Field(min_length=10,max_length=1500)


@router.post('/api/officer/incidents/{code}/tasks/{order_id}/reassign')
def reassign_task(code: str, order_id: UUID, req: ReassignTask, p: P):
    from services.tools import task_ownership
    if not task_ownership.enabled():
        raise HTTPException(404,'Task reassignment is disabled')
    with _connect() as db:
        incident=desk.central_incident(db,code,p,write=True)
        order=db.execute('SELECT * FROM incident_work_orders WHERE id=%s AND incident_id=%s FOR UPDATE',(order_id,incident['incident_id'])).fetchone()
        if not order:
            raise HTTPException(404,'Task not found')
        result=task_ownership.move(db,incident,order,req.department_id,req.reason)
        desk.audit(db,incident,p,'task_reassignment',work_order_id=str(order_id),department_id=req.department_id,blocked=result['blocked'])
        return result
