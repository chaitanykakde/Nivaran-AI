"""Deterministic SLA thresholds and transactional scoped alert publication."""
from nivaran_contracts.messaging import SlaWorkflowEvent
from services.tools.outbox import publish


def tier(elapsed: float, remaining: float, historical_seconds: float | None = None):
    if remaining <= 0:
        return "BREACHED", "DEADLINE"
    if remaining <= 3600:
        return "CRITICAL", "FINAL_HOUR"
    if elapsed >= .75 or remaining < 21600:
        return "HIGH_RISK", "TIME_WINDOW"
    if historical_seconds is not None and historical_seconds > remaining:
        return "HIGH_RISK", "HISTORICAL_DURATION"
    if elapsed >= .5:
        return "WATCH", "HALF_ELAPSED"
    return None


def scan_orders(db, limit=100):
    rows = db.execute(
        """SELECT w.*,i.workflow_version,i.enrichment_snapshot,
             extract(epoch FROM now()-w.created_at)/greatest(1,extract(epoch FROM w.due_at-w.created_at)) elapsed,
             extract(epoch FROM w.due_at-now()) remaining
           FROM incident_work_orders w JOIN incidents i USING(incident_id)
           WHERE w.work_round=i.work_round AND w.status IN ('ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','REVISION_REQUESTED')
             AND (w.due_at<=now()+interval '6 hours' OR now()>=w.created_at+(w.due_at-w.created_at)/2
               OR ((i.enrichment_snapshot->>'historical_sample_count')::int>=2
                   AND w.due_at<=now()+(i.enrichment_snapshot->>'historical_mean_days')::float*interval '1 day'))
           ORDER BY w.due_at LIMIT %s FOR UPDATE OF w SKIP LOCKED""", (limit,),
    ).fetchall()
    count = 0
    for row in rows:
        snapshot = row["enrichment_snapshot"] or {}
        historical = snapshot.get("historical_mean_days") if snapshot.get("historical_sample_count",0)>=2 else None
        risk = tier(float(row["elapsed"]),float(row["remaining"]), historical*86400 if historical is not None else None)
        if not risk:
            continue
        level, rule = risk
        audiences = [(row["department_id"], "SLA_DEPT_REMINDER")]
        if level in {"CRITICAL","BREACHED"}:
            audiences.append(("ADDRESSAL", "SLA_CENTRAL_ESCALATION"))
        for audience,event_type in audiences:
            inserted = db.execute(
                """INSERT INTO sla_alert_log(work_order_id,deadline_version,tier,audience_key,rule,elapsed_fraction,remaining_seconds)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING work_order_id""",
                (row["id"],row["due_at"],level,audience,rule,row["elapsed"],row["remaining"]),
            ).fetchone()
            if inserted:
                event = SlaWorkflowEvent(incident_id=row["incident_id"],work_round=row["work_round"],
                    workflow_version=row["workflow_version"],work_order_id=row["id"],
                    deadline_version=int(row["due_at"].timestamp()*1000000),tier=level,audience_key=audience)
                publish(db,event_type,f"sla:{row['id']}:{event.deadline_version}:{level}:{audience}",
                        row["incident_id"],event.model_dump(mode="json"))
                count += 1
    return count
