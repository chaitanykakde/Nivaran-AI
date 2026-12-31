"""Apply a validated planner disposition within the worker's transaction."""
from datetime import datetime, timezone
import os

from psycopg.types.json import Jsonb

from nivaran_contracts.agent_tools import Chronic, Dispatch, Handoff, Informational, Joint
from nivaran_contracts.notices import NoticeResolution
from services.tools.work_orders import dependencies
from services.tools.proof_policy import next_brief_version
from services.tools.outbox import publish
from domain.incident_desk import add_orders
from guards.officer_auth import OfficerPrincipal
from security import scrub_text

AGENT = OfficerPrincipal("planner", "AI_SYSTEM", "RESOLVING_OFFICER", None, None, False)


def audit(db, iid, stage, usage, confidence, reason, *, decision=None, public_explanation=None):
    metadata = {"ai_audit": {"actor":"AI_SYSTEM", "model":usage.model, "confidence":confidence,
        "timestamp":datetime.now(timezone.utc).isoformat(), "reasoning":scrub_text(reason)},
        "model":usage.model,"confidence":confidence,"decision_reason":scrub_text(reason),
        "decision":decision,"public_explanation":public_explanation or [],"input_tokens":usage.input_tokens,"output_tokens":usage.output_tokens}
    db.execute(
        """INSERT INTO audit_logs(actor,actor_type,actor_id,incident_id,action,metadata)
           VALUES ('AI_SYSTEM','AI_SYSTEM',%s,%s,%s,%s)""", (stage,iid,stage,Jsonb(metadata)),
    )


def handoff(db, iid, reason):
    db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE',status='IN_REVIEW',updated_at=now() WHERE incident_id=%s",(iid,))
    db.execute("""UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true,routing_reason_code=%s
                  WHERE incident_id=%s AND NOT is_historical""",(reason,iid))


def close(db, incident, note, *, verify=None):
    iid = incident["incident_id"]
    from nivaran_catalog.live_policy import enabled
    if enabled():
        from services.tools.policy_runtime import assert_incident_current
        if not assert_incident_current(db,iid):
            raise ValueError("Current policy requires information or human review")
    db.execute("UPDATE incidents SET status='RESOLVED_PENDING_ACK',resolved_at=now(),updated_at=now() WHERE incident_id=%s",(iid,))
    db.execute("UPDATE joint_work_orders SET status='COMPLETED' WHERE incident_id=%s AND status='ACTIVE'",(iid,))
    rows = db.execute(
        """UPDATE grievances SET status='RESOLVED_PENDING_ACK',resolution_text=%s,resolution_actor='AI_SYSTEM',
             resolved_at=now(),updated_at=now() WHERE incident_id=%s AND NOT is_historical RETURNING grievance_id""",
        (scrub_text(note),iid),
    ).fetchall()
    if verify is not None:
        verify()
    for row in rows:
        gid=row["grievance_id"]
        db.execute(
            """INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload)
               VALUES (%s,'CITIZEN_NOTIFY','GRIEVANCE',%s,%s) ON CONFLICT DO NOTHING""",
            (f"agent-confirm:{iid}:{incident['work_round']}:{gid}",gid,Jsonb({"template":"CONFIRMATION_REQUEST"})),
        )


def apply_plan(db, incident, plan, usage, context):
    iid = incident["incident_id"]
    from nivaran_catalog.live_policy import enabled
    if enabled():
        from services.tools.policy_runtime import assert_incident_current
        if not assert_incident_current(db,iid):
            handoff(db,iid,"POLICY_REVIEW_REQUIRED")
            return
    action = next(tool for tool in plan.tool_calls if not isinstance(tool, Chronic))
    for tool in plan.tool_calls:
        if isinstance(tool, Chronic):
            if incident["recurrence_count"] < 3:
                raise ValueError("Chronic recurrence threshold was not met")
            publish(db,"INCIDENT_CHRONIC_NOTICE",f"chronic:{iid}:{incident['work_round']}",iid,
                    {"incident_id":str(iid),"recurrence_count":incident["recurrence_count"],
                     "recommendation":scrub_text(tool.recommendation)})
    if plan.confidence < .75 or isinstance(action,Handoff):
        handoff(db,iid,"PLANNER_HUMAN_REVIEW")
    elif isinstance(action,NoticeResolution):
        from services.tools.notice_resolution import resolve_notice

        outcome = resolve_notice(db,incident,action,plan.confidence,context)
        audit(db,iid,"planner.notice_resolution",usage,plan.confidence,outcome,decision=outcome)
        if outcome == "ALREADY_PROCESSED":
            return
    elif isinstance(action,Informational):
        # Apply only an independently authorized informational correction.
        approved = db.execute(
            """SELECT a.grievance_id,a.entry_id,a.approved_phone FROM demo_resolution_authorizations a
               JOIN grievances g USING(grievance_id) JOIN category_master c USING(category_id)
               WHERE g.incident_id=%s AND NOT g.is_historical AND c.auto_resolution_allowed
                 AND NOT c.sensitive AND NOT c.identity_hiding
                 AND g.context_health IN ('OK','NOVEL_CASE')
                 AND NOT g.sensitive AND NOT g.identity_hiding AND g.disputed_at IS NULL
                 AND NOT g.is_compound AND upper(coalesce(g.intake_confidence::text,''))='HIGH'
                 AND a.applied_at IS NULL FOR UPDATE OF a""",(iid,),
        ).fetchall()
        if (os.getenv("DEMO_RESOLUTION_ENABLED") != "1"
            or plan.confidence<.9 or len(approved)!=1 or incident["member_count"]!=1
            or approved[0]["entry_id"] not in action.catalog_reference_ids
            or not context.get("informational_reference_ids")):
            handoff(db,iid,"INFORMATIONAL_AUTHORITY_REQUIRED")
        else:
            authorization = approved[0]
            updated = db.execute(
                "UPDATE demo_service_directory SET public_phone=%s WHERE entry_id=%s",
                (authorization["approved_phone"],authorization["entry_id"]),
            )
            readback = db.execute(
                "SELECT public_phone FROM demo_service_directory WHERE entry_id=%s",
                (authorization["entry_id"],),
            ).fetchone()
            if updated.rowcount != 1 or not readback or readback["public_phone"]!=authorization["approved_phone"]:
                raise ValueError("Authorized informational correction could not be verified")
            db.execute("UPDATE demo_resolution_authorizations SET applied_at=now() WHERE grievance_id=%s",
                       (authorization["grievance_id"],))
            close(db,incident,"The authorized synthetic directory correction was applied and verified.")
    else:
        tasks = action.tasks if isinstance(action,Joint) else [action]
        allowed = set(context["department_ids"])
        graph = dependencies(tasks,allowed)
        brief = plan.verification_brief
        if set(brief.department_checklists) != set(graph):
            raise ValueError("Verification checklist does not match dispatch")
        orders = add_orders(db,incident,AGENT,list(graph),
                            "Review the attached incident checklist.",False,automated=True)
        by_dept={order["department_id"]:order["id"] for order in orders}
        for task in tasks:
            db.execute("UPDATE incident_work_orders SET instructions=%s WHERE id=%s",
                       (scrub_text(task.instructions),by_dept[task.department_id]))
            for predecessor in graph[task.department_id]:
                db.execute("INSERT INTO work_order_dependencies VALUES (%s,%s)",
                           (by_dept[predecessor],by_dept[task.department_id]))
    db.execute(
        """INSERT INTO incident_agent_memory(incident_id,work_round,brief_version,verification_brief,planner_result,model)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (iid,incident["work_round"],next_brief_version(db,iid,incident["work_round"]),
         Jsonb(plan.verification_brief.model_dump()) if plan.verification_brief else None,
         Jsonb({"reason_code":plan.reason_code,"confidence":plan.confidence}),usage.model),
    )
    audit(db,iid,"planner.apply",usage,plan.confidence,plan.plan_summary,decision=action.tool,public_explanation=plan.public_explanation)
