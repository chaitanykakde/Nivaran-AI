"""Claim one planner job, infer outside a transaction, and fence the result."""
import logging

from nivaran_catalog.tracing import trace_url_for
from nivaran_catalog.usage import usage_context

from psycopg.rows import dict_row

from agents.planner.service import plan
from agents.provider import Usage
from agents.telemetry import generation
from nivaran_contracts.messaging import IncidentWorkflowEvent
from nivaran_db.conn import connect
from services.tools.incident_actions import apply_plan, audit, handoff
from services.tools.notice_read import read_official_notices
from services.tools.outbox import claim, fence, finish
from services.tools.proof_policy import proof_context, requires_proof

from security import scrub_text

logger = logging.getLogger(__name__)
MAX_RETRIES = 2


def _location(member):
    """Move the saved place out of the row and into one object for the model."""
    def text(key):
        value = (member.pop(key) or "").strip()
        return None if not value or value.startswith("GPS pin (") else scrub_text(value)

    return {"taluka": text("broad_location_taluka"), "place": text("broad_location_locality"),
            "address": text("address"), "landmark": text("nearby_landmark"),
            "has_gps_pin": bool(member.pop("has_gps_pin"))}


def run_once(*, fixture=None):
    with connect() as db:
        db.row_factory = dict_row
        job = claim(db,"INCIDENT_PLANNER_REQUESTED")
        if not job:
            return False
        event=IncidentWorkflowEvent.model_validate(job["payload"])
        members=db.execute(
            """SELECT submitted_at,scrubbed_summary,intake_confidence,category_id,responsible_department_id,secondary_category_ids,precedent_ids,
                      taluka_id, sensitive OR identity_hiding OR is_compound OR disputed_at IS NOT NULL AS notice_blocked,
                      COALESCE(NULLIF(complaint_text, ''), scrubbed_summary) AS notice_question,
                      ext_metadata->>'addressal_planner_department' AS addressal_planner_department,
                      priority,broad_location_taluka,broad_location_locality,address,nearby_landmark,
                      latitude IS NOT NULL AND longitude IS NOT NULL AS has_gps_pin
               FROM grievances WHERE incident_id=%s AND NOT is_historical ORDER BY grievance_id LIMIT 20""",
            (event.incident_id,),
        ).fetchall()
        for member in members:
            member["location"] = _location(member)
        catalog=db.execute(
            """SELECT c.category_id,c.category,c.responsible_department_id AS department_id,d.department_name
               FROM category_master c LEFT JOIN department_directory d ON d.department_id=c.responsible_department_id
               WHERE c.category_id=ANY(%s) ORDER BY c.category_id""",
            (list({category for member in members for category in
                   [member["category_id"],*(member["secondary_category_ids"] or [])]}),),
        ).fetchall()
        from services.tools.agent_policy_context import effective_catalog
        effective = effective_catalog(db,members)
        if effective is not None:
            catalog=effective
        if len(members) == 1:
            member = members[0]
            if member.get("addressal_planner_department") == member["responsible_department_id"]:
                corrected = db.execute(
                    "SELECT department_id,department_name FROM department_directory WHERE department_id=%s",
                    (member["responsible_department_id"],),
                ).fetchone()
                if corrected:
                    catalog = [{**row, **corrected} for row in catalog if row["category_id"] == member["category_id"]][:1]
        incident_context = db.execute(
            "SELECT enrichment_snapshot,recurrence_count,sla_deadline::text FROM incidents WHERE incident_id=%s",
            (event.incident_id,),
        ).fetchone()
        precedent_ids = list(dict.fromkeys(gid for member in members for gid in (member["precedent_ids"] or [])))[:6]
        precedents = db.execute(
            """SELECT grievance_id,left(scrubbed_summary,350) AS summary,left(resolution_text,550) AS resolution
               FROM grievances WHERE grievance_id=ANY(%s) AND status IN ('RESOLVED','CLOSED')
               AND category_id NOT IN (SELECT category_id FROM category_master WHERE sensitive OR identity_hiding)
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
        snapshot.pop("official_notices", None)
        official_notices = []
        if os.getenv("NIVARAN_OFFICIAL_NOTICES") == "1" and len(members) == 1 and not members[0]["notice_blocked"]:
            member = members[0]
            official_notices = read_official_notices(
                member["responsible_department_id"],member["category_id"],member["taluka_id"],
                member["notice_question"] or "",fresh=True,
            )
        for member in members:
            member.pop("notice_question")
            member.pop("notice_blocked")
            member.pop("addressal_planner_department", None)
        if incident_context:
            incident_context["enrichment_snapshot"] = snapshot
        # URLs are delivered from database evidence after execution, never through the model.
        official_notices = [
            {**{key:value for key,value in item.items() if key not in {"source_url","effective_from","valid_until"}},
             "effective_from":item["effective_from"].isoformat(), "valid_until":item["valid_until"].isoformat()}
            for item in official_notices
        ]
        context={"members":members,"department_ids":list(dict.fromkeys(row["department_id"] for row in catalog)),
                 "departments":catalog,
                 "precedents":precedents,"images":[row["intake_image_summary"] for row in photos],
                 "incident":incident_context,"informational_reference_ids":[row["entry_id"] for row in references],
                 "photo_required":requires_proof(proof_context(db,event.incident_id)),
                 "official_notices":official_notices}

    try:
        with usage_context(incident_id=str(event.incident_id), trace_url=trace_url_for(str(event.incident_id))):
            result,usage=plan(context,fixture=fixture)
    except Exception as exc:
        logger.warning("Planning failed for incident %s (%s)", event.incident_id, type(exc).__name__)
        result,usage=None,Usage("unavailable",None,None)
    if result:
        generation(event.incident_id,"planner",usage,{"reason_code":result.reason_code,"confidence":result.confidence})
    with connect() as db:
        db.row_factory=dict_row
        from nivaran_catalog.live_policy import current
        current(db,lock=True)
        if not fence(db,job):
            return True
        incident=db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(event.incident_id,)).fetchone()
        if result is None and job["retry_count"] < MAX_RETRIES:
            finish(db,job,retry=True)
            return True
        if (incident and incident["routing_lane"]=="AI_LANE" and not incident["ai_taken_over_at"]
            and incident["status"] in ("OPEN","IN_REVIEW","REOPENED")
            and incident["work_round"]==event.work_round and incident["workflow_version"]==event.workflow_version):
            try:
                with db.transaction():
                    if result is None:
                        raise ValueError("Planner unavailable")
                    apply_plan(db,incident,result,usage,context)
            except Exception as exc:
                # The savepoint is rolled back. An officer gets the case instead of
                # the same job failing again and again.
                logger.warning("Plan not applied for incident %s (%s)", event.incident_id, type(exc).__name__)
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
        logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
        while True:
            try:
                worked = run_once()
            except Exception:
                # For example a database restart. The lease returns the job to the queue.
                logger.exception("Worker cycle failed")
                time.sleep(5)
                continue
            if not worked:
                time.sleep(1)

