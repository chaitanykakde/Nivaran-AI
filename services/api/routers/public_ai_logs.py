"""Public projections of workflow decisions. Never serialize internal records."""
import os

from fastapi import APIRouter, HTTPException, Query, Response

from .officer import _connect
from domain import telemetry
from .public_telemetry import normalize_case
from nivaran_contracts.public_explanations import approved_explanation
from services.tools.notice_read import verified_citations

router = APIRouter(prefix="/api/public/ai-logs", tags=["public transparency"])
MASK = "[REDACTED FOR CITIZEN SAFETY]"
PROJECTION = """
SELECT g.draft_id,g.grievance_id AS grievance_code,i.incident_code,g.category_id AS category_code,
       c.category AS category_name,t.taluka_name,g.status,g.submitted_at AS created_at,
       i.routing_lane,g.detected_language,g.intake_confidence,g.cluster_decision,
       i.recurrence_count,i.is_chronic_hotspot,g.routing_reason_code,
       g.anon_relay_token IS NOT NULL AS masked_relay,
       (i.is_private_isolated OR EXISTS (
           SELECT 1 FROM grievances m JOIN category_master mc USING(category_id)
           WHERE m.incident_id=i.incident_id AND (m.sensitive OR m.identity_hiding OR mc.sensitive
             OR mc.identity_hiding OR m.anon_relay_token IS NOT NULL
             OR m.category_id IN ('C010','C017','C018','C026','C030'))
       )) AS is_privacy_shielded,
       CASE WHEN i.resolved_at>=g.submitted_at
            THEN (extract(epoch FROM i.resolved_at-g.submitted_at)*1000)::bigint END AS total_pipeline_ms
FROM grievances g JOIN incidents i USING(incident_id)
JOIN category_master c ON c.category_id=g.category_id
LEFT JOIN talukas t ON t.taluka_id=g.taluka_id
WHERE NOT g.is_historical
  AND g.grievance_id=ANY(%s)
  AND NOT EXISTS (
      SELECT 1 FROM grievances member WHERE member.incident_id=i.incident_id
          AND NOT member.grievance_id=ANY(%s)
  )
"""
FIELDS = ("grievance_code","incident_code","category_code","category_name","taluka_name",
          "routing_lane","status","is_privacy_shielded","total_pipeline_ms","created_at")

published_demo_cases = telemetry.published_demo_cases

def summary(row):
    public = {key:row[key] for key in FIELDS}
    if row["is_privacy_shielded"]:
        public.update(category_code=None,category_name=MASK,taluka_name=MASK)
    return public


def log_summary(case):
    return {
        "grievance_code": case["id"], "incident_code": case["incident_id"],
        "category_name": MASK if case["shielded"] else None, "taluka_name": case["taluka"],
        "status": case["status"], "is_privacy_shielded": case["shielded"],
        "created_at": case["submitted_at"], "routing_lane": "HUMAN_QUEUE" if case["shielded"] else None,
        "total_pipeline_ms": None,
    }


@router.get("/recent")
def recent(response: Response, limit: int = Query(10, ge=1, le=10)):
    response.headers["Cache-Control"] = "no-store"
    with _connect() as db:
        rows = telemetry.recent(db, telemetry.published_cases(db), limit)["cases"]
        return {"grievances": [log_summary(row) for row in rows]}


def projected_trace(snapshot):
    names = {"INTAKE": "Intake", "ENRICHMENT": "Case memory", "POLICY": "Policy router",
             "PLANNER": "Planner / Addressal", "JUDGE": "Completion judge", "OPERATIONS": "Operations",
             "CITIZEN": "Citizen decision"}
    audit = [{
        "actor_type": event["actor"], "action": event["kind"], "stage": names.get(event["stage"], event["stage"]),
        "rationale": event["summary"], "proposed_action": event["verdict"],
        "created_at": event["occurred_at"], "model": event["model"], "confidence": event["confidence"],
    } for event in snapshot["events"]]
    return {"grievance": log_summary(snapshot["case"]), "audit": audit, "stages": [],
            "sla_alerts": [], "judge_decisions": [], "work_orders": [], "official_notices": [],
            "advisory": "Workflow decisions are shown using the public audit projection."}


@router.get("/{code}")
def detail(code: str, response: Response):
    response.headers["Cache-Control"] = "no-store"
    code = normalize_case(code)
    with _connect() as db:
        allowed = telemetry.published_cases(db)
        snapshot = telemetry.read_case(db, allowed, code, limit=500)
        if snapshot is None:
            raise HTTPException(404,"Case not found")
        # Rich sections query the entire incident, so use them only when it can
        # be shown in full. The shared event projection covers all other cases.
        if snapshot["case"]["shielded"] or not snapshot["case"]["incident_id"]:
            return projected_trace(snapshot)
        row=db.execute(PROJECTION+"""
            AND (g.grievance_id=%s OR i.incident_code=%s)
            ORDER BY g.submitted_at DESC,g.grievance_id DESC LIMIT 1""",
            (allowed,allowed,code,code)).fetchone()
        if not row or row["is_privacy_shielded"]:
            return projected_trace(snapshot)
        shield=row["is_privacy_shielded"]
        stages=[
            {"name":"Intake","language":None if shield else row["detected_language"],
             "confidence":None if shield else row["intake_confidence"]},
            {"name":"Enrichment","decision":None if shield else row["cluster_decision"],
             "recurrence_count":None if shield else row["recurrence_count"],
             "chronic_hotspot":None if shield else row["is_chronic_hotspot"],"rag_excluded":shield},
            {"name":"Policy Shield","lane":row["routing_lane"],
             "reason":"PROTECTED_REVIEW" if shield else row["routing_reason_code"],
             "auto_close_blocked":shield,"blind_relay":bool(row["masked_relay"])},
        ]
        alerts=db.execute("""
            SELECT DISTINCT a.tier FROM sla_alert_log a JOIN incident_work_orders w ON w.id=a.work_order_id
            JOIN incidents i USING(incident_id) WHERE i.incident_code=%s ORDER BY a.tier
        """,(row["incident_code"],)).fetchall()
        decisions = db.execute("""
            SELECT DISTINCT s.judge_verdict->>'verdict' AS verdict, s.reason_code,
                   CASE WHEN jsonb_typeof(s.judge_verdict->'confidence')='number'
                        THEN s.judge_verdict->'confidence' END AS confidence,
                   w.verification_attempts,s.created_at
            FROM work_order_submissions s JOIN incident_work_orders w ON w.id=s.work_order_id
            JOIN incidents i USING(incident_id) WHERE i.incident_code=%s
            ORDER BY s.created_at LIMIT 50
        """,(row["incident_code"],)).fetchall() if not shield else []
        work = db.execute("""
            SELECT w.department_id, w.status, w.proof_required,
                   ARRAY(SELECT predecessor.department_id
                         FROM work_order_dependencies d
                         JOIN incident_work_orders predecessor ON predecessor.id=d.predecessor_id
                         WHERE d.successor_id=w.id ORDER BY predecessor.department_id) AS depends_on
            FROM incident_work_orders w JOIN incidents i USING(incident_id)
            WHERE i.incident_code=%s AND w.work_round=i.work_round
            ORDER BY w.department_id
        """,(row["incident_code"],)).fetchall() if not shield else []
        if shield:
            planner_summary = "Privacy rules require human review. Case evidence and department assignments are withheld."
        elif len(work)>1:
            planner_summary = "The incident has a joint work order. Each department must complete its assigned work before closure."
        elif work:
            planner_summary = "The incident has one department work order. Physical repairs require after-repair evidence when marked below."
        else:
            planner_summary = "No current department work order is recorded."
        explanations = {
            "PASS":"The verifier recorded evidence that met the assigned checklist at the time of review.",
            "REVISION_REQUESTED":"The verifier found that the submission did not establish the required work. The department must provide revised evidence or an officer must review it.",
            "DEGRADED_JUDGE":"Automated verification was unavailable. The department's submission requires officer review.",
            "WORK_COMPLETED":"The department submitted completed work for human review.",
        }
        for decision in decisions:
            decision["explanation"] = explanations.get(decision["verdict"] or decision["reason_code"],
                "The system recorded a verification state change.")
        audit=db.execute("""
            SELECT CASE WHEN a.action LIKE 'grievance.feedback.%%' THEN 'CITIZEN'
                        ELSE COALESCE(a.actor_type,a.actor) END AS actor_type,a.action,a.created_at,
                   CASE WHEN a.action LIKE 'draft.%%' OR a.action='grievance.committed' THEN 'Intake'
                        WHEN a.action='comp2.enriched' THEN 'Enrichment'
                        WHEN a.action='comp3.routed' THEN 'Policy shield'
                        WHEN a.action LIKE 'planner.%%' THEN 'Agent 1 · Planner'
                        WHEN a.action LIKE 'judge.%%' THEN 'Agent 2 · Completion judge'
                        WHEN a.action LIKE 'grievance.feedback.%%' THEN 'Citizen confirmation'
                        ELSE 'Officer workflow' END AS stage,
                   CASE WHEN a.action IN ('draft.started','draft.clarified')
                        AND a.model_meta->>'intake_decision' IN ('AWAITING_CONFIRM','NEEDS_INFO')
                        THEN a.model_meta->>'intake_decision' END AS intake_decision,
                   CASE WHEN a.action IN ('draft.started','draft.clarified') AND a.model_meta->>'public_reply' IN (
                        'Please share a little more detail.',
                        'Please describe the civic issue in Nanded district so I can help.',
                        'Please share the missing details so I can prepare the complaint.')
                        THEN a.model_meta->>'public_reply' END AS intake_reply,
                   a.metadata->>'decision' AS recorded_decision,
                   COALESCE(a.metadata->'public_explanation',a.model_meta->'public_explanation') AS explanation_candidate,
                   left(a.metadata->'ai_audit'->>'model',120) AS model,
                   CASE WHEN jsonb_typeof(a.metadata->'ai_audit'->'confidence')='number'
                        THEN a.metadata->'ai_audit'->'confidence' END AS confidence
            FROM audit_logs a LEFT JOIN incidents i ON i.incident_id=a.incident_id
            WHERE (a.grievance_id=%s OR i.incident_code=%s OR a.draft_id=%s)
              AND a.action IN ('draft.started','draft.clarified','draft.edited','draft.location',
                   'draft.location.outside_nanded','draft.attachment','draft.attachment.removed',
                   'draft.attachments.done','draft.attachments.skipped','grievance.committed',
                   'comp2.enriched','comp3.routed','planner.apply','planner.degraded','judge.apply',
                   'officer.incident_takeover','officer.incident_approve_resolution',
                   'officer.atr_proof_uploaded','officer.work_order_in_progress',
                   'grievance.feedback.confirm','grievance.feedback.dispute')
            ORDER BY a.created_at,a.action LIMIT 100
        """,(row["grievance_code"],row["incident_code"],row["draft_id"])).fetchall()
        rationale = {
            "draft.location":"Intake recorded or corrected the reported location.",
            "grievance.committed":"The citizen confirmed the draft and a grievance was filed.",
            "comp2.enriched":"Enrichment linked the grievance to an incident and checked prior cases.",
            "comp3.routed":"Policy checks selected the incident's handling lane.",
            "planner.degraded":"The planner could not safely apply a plan. An officer must review the incident.",
            "officer.work_order_in_progress":"The department accepted the work order and started work.",
            "officer.incident_takeover":"An Addressal Officer took ownership of the incident.",
            "officer.incident_approve_resolution":"An Addressal Officer approved the submitted work for citizen confirmation.",
            "grievance.feedback.confirm":"The citizen confirmed the resolution.",
            "grievance.feedback.dispute":"The citizen disputed the resolution and requested further review.",
        }
        for item in audit:
            decision = item.pop("recorded_decision")
            action = item["action"]
            candidate = item.pop("explanation_candidate")
            stage = {"draft.started":"intake","draft.clarified":"intake","planner.apply":"planner","judge.apply":"judge"}.get(action)
            item["agent_explanation"] = approved_explanation(stage,candidate) if stage and not shield else []
            item["rationale"] = rationale.get(action)
            if action == "planner.apply":
                item["rationale"] = planner_summary
                if not shield and decision in {
                    "open_department_work_order","open_joint_work_order","handoff_to_human","auto_resolve_informational",
                    "resolve_with_official_notice",
                }:
                    item["proposed_action"] = decision
            elif action == "judge.apply":
                item["rationale"] = (
                    explanations[decision] if not shield and decision in {"PASS","REVISION_REQUESTED"}
                    else "The Judge recorded a verification result. See the completion verification section for available outcomes."
                )
        if shield:
            audit=[{**item,"model":None,"confidence":None,"intake_reply":None} for item in audit]
        citations = verified_citations(db,row["grievance_code"]) if not shield and os.getenv("NIVARAN_OFFICIAL_NOTICES")=="1" else []
        return {"grievance":{**summary(row), "status":snapshot["case"]["status"], "next_actor":snapshot["case"]["next_actor"]},"stages":stages,"sla_alerts":alerts,"judge_decisions":decisions,"audit":audit,
                "official_notices":citations,
                "planner_summary":planner_summary,"work_orders":work,
                "advisory":"AI-Assisted Verification — Not Verified Fact"}
