"""Project current workflow handoffs for the officer desk and watchdog."""
# A handoff alert measures time in the current stage. It does not alter the case SLA.
HANDOFF = """
LEFT JOIN LATERAL (
    SELECT CASE
        WHEN i.routing_lane IS NULL THEN 'ROUTING'
        WHEN i.status IN ('OPEN','IN_REVIEW','REOPENED') AND i.routing_lane='AI_LANE' THEN 'PLANNING'
        WHEN i.status IN ('OPEN','IN_REVIEW','REOPENED') THEN 'ADDRESSAL_DISPATCH'
        WHEN i.status IN ('WORK_COMPLETED','READY_FOR_CENTRAL_APPROVAL') THEN 'ADDRESSAL_APPROVAL'
        WHEN pending.since IS NOT NULL THEN 'VERIFICATION'
        WHEN i.status IN ('WAITING_ON_DEPT','PARTIALLY_RESOLVED') THEN 'DEPARTMENT_WORK'
    END AS stage,
    COALESCE(pending.since, i.updated_at) AS since
    FROM (SELECT min(w.updated_at) AS since FROM incident_work_orders w
          WHERE w.incident_id=i.incident_id AND w.work_round=i.work_round
            AND w.status='PENDING_VERIFICATION') pending
    WHERE i.status NOT IN ('CLOSED','RESOLVED','RESOLVED_PENDING_ACK')
) handoff ON true
CROSS JOIN LATERAL (
    SELECT CASE handoff.stage
        WHEN 'ROUTING' THEN handoff.since + interval '5 minutes'
        WHEN 'PLANNING' THEN handoff.since + interval '5 minutes'
        WHEN 'VERIFICATION' THEN handoff.since + interval '5 minutes'
        WHEN 'ADDRESSAL_DISPATCH' THEN least(i.sla_deadline, handoff.since + interval '2 hours')
        WHEN 'ADDRESSAL_APPROVAL' THEN least(i.sla_deadline, handoff.since + interval '2 hours')
        WHEN 'DEPARTMENT_WORK' THEN i.sla_deadline
    END AS due
) handoff_deadline
"""


def scan_handoffs(db, limit=100):
    rows = db.execute(
        """SELECT i.incident_id,handoff.stage,handoff.since
           FROM incidents i """ + HANDOFF + """
           WHERE handoff.stage IS NOT NULL AND handoff_deadline.due <= now()
             AND EXISTS (SELECT 1 FROM grievances g WHERE g.incident_id=i.incident_id AND NOT g.is_historical)
             AND NOT EXISTS (
                 SELECT 1 FROM audit_logs a WHERE a.incident_id=i.incident_id
                   AND a.action='sla.handoff_delayed'
                   AND a.metadata @> jsonb_build_object('stage',handoff.stage,'since',handoff.since)
             )
           ORDER BY handoff_deadline.due LIMIT %s FOR UPDATE OF i SKIP LOCKED""",
        (limit,),
    ).fetchall()
    for row in rows:
        db.execute(
            """INSERT INTO audit_logs(actor,actor_type,actor_id,action,reason_code,incident_id,metadata)
               VALUES ('SYSTEM_WORKER','SYSTEM_WORKER','sla-watchdog','sla.handoff_delayed',
                       'HANDOFF_DELAY',%s,jsonb_build_object('stage',%s::text,'since',%s::timestamptz))""",
            (row["incident_id"], row["stage"], row["since"]),
        )
    return len(rows)
