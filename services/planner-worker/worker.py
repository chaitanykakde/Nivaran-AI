"""Claim one planner job, infer outside a transaction, and fence the result."""
import logging

from psycopg.rows import dict_row

from agents.planner.service import plan
from agents.provider import Usage
from agents.telemetry import generation
from nivaran_contracts.messaging import IncidentWorkflowEvent
from nivaran_db.conn import connect
from services.tools.incident_actions import apply_plan, audit, handoff
from services.tools.outbox import claim, fence, finish
from services.tools.proof_policy import proof_context, requires_proof

logger = logging.getLogger(__name__)

def run_once(*, fixture=None):
    with connect() as db:
        db.row_factory = dict_row
        job = claim(db,"INCIDENT_PLANNER_REQUESTED")
        if not job:
            return False
        event=IncidentWorkflowEvent.model_validate(job["payload"])
        members=db.execute(
            """SELECT scrubbed_summary,intake_confidence,category_id,responsible_department_id,secondary_category_ids,precedent_ids
               FROM grievances WHERE incident_id=%s AND NOT is_historical ORDER BY grievance_id LIMIT 20""",
            (event.incident_id,),
        ).fetchall()
        catalog=db.execute(
            """SELECT DISTINCT responsible_department_id AS department_id FROM category_master WHERE category_id=ANY(%s)""",
            (list({category for member in members for category in
                   [member["category_id"],*(member["secondary_category_ids"] or [])]}),),
        ).fetchall()
        incident_context = db.execute(
            "SELECT enrichment_snapshot,recurrence_count,sla_deadline::text FROM incidents WHERE incident_id=%s",
            (event.incident_id,),
        ).fetchone()
        precedent_ids = list(dict.fromkeys(gid for member in members for gid in (member["precedent_ids"] or [])))[:6]
        precedents = db.execute(
            """SELECT grievance_id,left(scrubbed_summary,350) AS summary,left(resolution_text,550) AS resolution
               FROM grievances WHERE grievance_id=ANY(%s) AND status IN ('RESOLVED','CLOSED')
               AND NOT sensitive AND NOT identity_hiding AND NOT precedent_excluded""",(precedent_ids,),
        ).fetchall()
        photos = db.execute(
            """SELECT a.intake_image_summary FROM grievance_attachments a JOIN grievances g USING(grievance_id)
               WHERE g.incident_id=%s AND NOT g.sensitive AND NOT g.identity_hiding
                 AND a.kind='citizen' AND a.intake_image_summary IS NOT NULL ORDER BY a.id LIMIT 6""",
            (event.incident_id,),
        ).fetchall()
        import os

        references = []
        if os.getenv("DEMO_RESOLUTION_ENABLED") == "1":
            references = db.execute(
                """SELECT a.entry_id FROM demo_resolution_authorizations a JOIN grievances g USING(grievance_id)
                   WHERE g.incident_id=%s AND a.applied_at IS NULL""",(event.incident_id,),
            ).fetchall()
        snapshot = dict((incident_context or {}).get("enrichment_snapshot") or {})
        official_notices = snapshot.pop("official_notices",[]) if os.getenv("NIVARAN_OFFICIAL_NOTICES") == "1" else []
        if incident_context:
            incident_context["enrichment_snapshot"] = snapshot
        # URLs are delivered from database evidence after execution, never through the model.
        official_notices = [{key:value for key,value in item.items() if key != "source_url"} for item in official_notices]
        context={"members":members,"department_ids":[row["department_id"] for row in catalog],
                 "precedents":precedents,"images":[row["intake_image_summary"] for row in photos],
                 "incident":incident_context,"informational_reference_ids":[row["entry_id"] for row in references],
                 "photo_required":requires_proof(proof_context(db,event.incident_id)),
                 "official_notices":official_notices}

    try:
        result,usage=plan(context,fixture=fixture)
    except Exception as exc:
        logger.warning("Planning failed for incident %s (%s)", event.incident_id, type(exc).__name__)
        result,usage=None,Usage("unavailable",None,None)
    if result:
        generation(event.incident_id,"planner",usage,{"reason_code":result.reason_code,"confidence":result.confidence})
    with connect() as db:
        db.row_factory=dict_row
        if not fence(db,job):
            return True
        incident=db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(event.incident_id,)).fetchone()
        if (incident and incident["routing_lane"]=="AI_LANE" and not incident["ai_taken_over_at"]
            and incident["status"] in ("OPEN","IN_REVIEW","REOPENED")
            and incident["work_round"]==event.work_round and incident["workflow_version"]==event.workflow_version):
            try:
                with db.transaction():
                    if result is None:
                        raise ValueError("Planner unavailable")
                    apply_plan(db,incident,result,usage,context)
            except (ValueError, KeyError):
                handoff(db,event.incident_id,"DEGRADED_PLANNER")
                audit(db,event.incident_id,"planner.degraded",usage,None,"Planning could not be safely applied")
        finish(db,job)
    return True


if __name__ == "__main__":
    import os
    import time

    if os.getenv("NIVARAN_AGENT_WORKER_ONCE") == "1":
        run_once()
    else:
        while True:
            if not run_once():
                time.sleep(1)

