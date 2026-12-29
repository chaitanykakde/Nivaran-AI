"""Incident-wide deterministic admission, called under the incident row lock."""
from nivaran_contracts.messaging import IncidentWorkflowEvent
from services.tools.outbox import publish

LOCKED = {"C010", "C017", "C018", "C026", "C030"}


def route(db, incident):
    iid = incident["incident_id"]
    from nivaran_catalog.live_policy import enabled
    if enabled():
        from services.tools.policy_runtime import assert_incident_current
        if not assert_incident_current(db,iid):
            db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE' WHERE incident_id=%s",(iid,))
            db.execute("UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true WHERE incident_id=%s AND NOT is_historical",(iid,))
            return True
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
    db.execute(
        """UPDATE incidents SET routing_lane=%s,provisional=false,
           updated_at=CASE WHEN routing_lane IS DISTINCT FROM %s OR provisional THEN now() ELSE updated_at END
           WHERE incident_id=%s""", (lane,lane,iid),
    )
    db.execute(
        """UPDATE grievances SET routing_lane=%s,
             routing_reason_code=CASE WHEN %s='INCIDENT_HUMAN_REVIEW'
                 THEN coalesce(routing_reason_code,%s) ELSE %s END,human_review=%s,
             status=CASE WHEN status='SUBMITTED' THEN 'IN_REVIEW' ELSE status END
           WHERE incident_id=%s AND NOT is_historical""", (lane,reason,reason,reason,lane=="HUMAN_QUEUE",iid),
    )
    if lane == "AI_LANE":
        event = IncidentWorkflowEvent(incident_id=iid,work_round=incident["work_round"],
                                      workflow_version=incident["workflow_version"])
        publish(db,"INCIDENT_PLANNER_REQUESTED",f"planner:{iid}:{event.work_round}:{event.workflow_version}",
                iid,event.model_dump(mode="json"))
    return True
