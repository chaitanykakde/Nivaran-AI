"""Incident-wide deterministic admission, called under the incident row lock."""
from time import monotonic

from nivaran_catalog.usage import record_usage_event, usage_context
from nivaran_contracts.messaging import IncidentWorkflowEvent
from services.tools.outbox import publish

LOCKED = {"C010", "C017", "C018", "C026", "C030"}


def record_assignment(db, incident, lane, reason, *, sync_status="IN_REVIEW"):
    """Apply the shared stage without overwriting individual citizen outcomes."""
    db.execute(
        """WITH changed AS (
               UPDATE grievances SET routing_lane=%s,human_review=%s,
                   routing_reason_code=CASE
                       WHEN %s IN ('INCIDENT_HUMAN_REVIEW','INCIDENT_POLICY_REVIEW','INCIDENT_STAGE_INHERITED')
                           AND routing_lane IS NOT DISTINCT FROM %s
                           THEN coalesce(routing_reason_code,%s)
                       ELSE %s END,
                   status=CASE WHEN status='SUBMITTED' THEN %s ELSE status END,updated_at=now()
               WHERE incident_id=%s AND NOT is_historical
                 AND status NOT IN ('CLOSED','RESOLVED','RESOLVED_PENDING_ACK')
                 AND (status='SUBMITTED' OR routing_lane IS DISTINCT FROM %s OR routing_reason_code IS NULL)
               RETURNING grievance_id
           )
           INSERT INTO audit_logs (actor,actor_type,action,grievance_id,incident_id,reason_code,metadata)
           SELECT 'SYSTEM','SYSTEM_WORKER','comp3.routed',grievance_id,%s,%s,
                  jsonb_build_object('lane',%s::text)
           FROM changed""",
        (lane,lane=="HUMAN_QUEUE",reason,lane,reason,reason,sync_status,incident["incident_id"],
         lane,incident["incident_id"],reason,lane),
    )


def inherit_work_stage(db, incident):
    status = incident["status"]
    if status in {"WAITING_ON_DEPT", "PARTIALLY_RESOLVED", "WORK_COMPLETED", "READY_FOR_CENTRAL_APPROVAL"}:
        lane = incident["routing_lane"]
        if lane in {"AI_LANE", "HUMAN_QUEUE"}:
            # Member statuses have no separate work-completed/central-approval states.
            member_status = "PARTIALLY_RESOLVED" if status == "PARTIALLY_RESOLVED" else "WAITING_ON_DEPT"
            record_assignment(db, incident, lane, "INCIDENT_STAGE_INHERITED", sync_status=member_status)


def route(db, incident):
    started = monotonic()
    with usage_context(incident_id=str(incident["incident_id"])):
        lane = _route(db, incident)
        if lane:
            record_usage_event("POLICY_SHIELD", "deterministic", "", started,
                               status="SHORT_CIRCUIT" if lane == "HUMAN_QUEUE" else "SUCCESS")
    return bool(lane)


def _route(db, incident):
    iid = incident["incident_id"]
    from nivaran_catalog.live_policy import enabled
    if enabled():
        from services.tools.policy_runtime import assert_incident_current
        if not assert_incident_current(db,iid):
            return assign(db, incident, "HUMAN_QUEUE", "INCIDENT_POLICY_REVIEW")
    members = db.execute(
        """SELECT g.category_id,g.sensitive,g.identity_hiding,g.disputed_at,g.context_health,g.needs_location_triage,
                  c.sensitive AS catalog_sensitive,c.identity_hiding AS catalog_hidden
           FROM grievances g JOIN category_master c USING(category_id)
           WHERE g.incident_id=%s AND NOT g.is_historical""", (iid,),
    ).fetchall()
    if not members or any(not row["context_health"] for row in members):
        return False
    if incident["ai_taken_over_at"]:
        reason = "CENTRAL_TAKEOVER"
    elif any(row["category_id"] in LOCKED or row["sensitive"] or row["identity_hiding"]
             or row["catalog_sensitive"] or row["catalog_hidden"] for row in members):
        reason = "POLICY_LOCK_SENSITIVE"
    elif any(row["disputed_at"] for row in members):
        reason = "DISPUTE_REOPEN"
    elif any(row["needs_location_triage"] for row in members):
        reason = "UNMAPPED_LOCATION_TRIAGE"
    elif any(row["context_health"].startswith("DEGRADED") for row in members):
        reason = "DEGRADED_CONTEXT"
    elif incident["routing_lane"] == "HUMAN_QUEUE":
        reason = "INCIDENT_HUMAN_REVIEW"
    else:
        reason = "PLANNER_ADMITTED"
    lane = "AI_LANE" if reason == "PLANNER_ADMITTED" else "HUMAN_QUEUE"
    return assign(db, incident, lane, reason)


def assign(db, incident, lane, reason):
    iid = incident["incident_id"]
    db.execute(
        """UPDATE incidents SET routing_lane=%s,provisional=false,
           status=CASE WHEN status='OPEN' THEN 'IN_REVIEW' ELSE status END,
           updated_at=CASE WHEN routing_lane IS DISTINCT FROM %s OR provisional OR status='OPEN'
                           THEN now() ELSE updated_at END
           WHERE incident_id=%s""", (lane,lane,iid),
    )
    record_assignment(db, incident, lane, reason)
    if lane == "AI_LANE":
        event = IncidentWorkflowEvent(incident_id=iid,work_round=incident["work_round"],
                                      workflow_version=incident["workflow_version"])
        publish(db,"INCIDENT_PLANNER_REQUESTED",f"planner:{iid}:{event.work_round}:{event.workflow_version}",
                iid,event.model_dump(mode="json"))
    return lane
