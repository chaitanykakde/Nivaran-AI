"""Transactional SLA inbox delivery; no external messages or citizen text.

An event is acknowledged only alongside its durable receipt. Obsolete deadlines
and completed/returned work get a SUPERSEDED receipt rather than a false alert.
"""

import logging

from nivaran_contracts.messaging import SlaWorkflowEvent
from psycopg.rows import dict_row

EVENT_TYPES = ("SLA_DEPT_REMINDER", "SLA_CENTRAL_ESCALATION")
ACTIVE = {"ASSIGNED", "IN_PROGRESS", "PARTIALLY_RESOLVED", "REVISION_REQUESTED"}


def deliver(db, job):
    event = SlaWorkflowEvent.model_validate(job["payload"])
    row = db.execute(
        """SELECT w.*,i.work_round AS current_round,i.workflow_version AS current_version,
                  i.status AS incident_status
           FROM incident_work_orders w JOIN incidents i USING(incident_id)
           WHERE w.id=%s AND w.incident_id=%s""",
        (event.work_order_id, event.incident_id),
    ).fetchone()
    if not row:
        raise ValueError("SLA work order is unavailable")
    expected = (
        "ADDRESSAL"
        if job["event_type"] == "SLA_CENTRAL_ESCALATION"
        else row["department_id"]
    )
    if event.audience_key != expected:
        raise ValueError("SLA notification audience does not match its work order")
    current = (
        row["status"] in ACTIVE
        and row["incident_status"] not in {"RESOLVED_PENDING_ACK", "RESOLVED", "CLOSED"}
        and event.work_round == row["work_round"] == row["current_round"]
        and event.workflow_version == row["current_version"]
        and event.deadline_version == int(row["due_at"].timestamp() * 1000000)
    )
    db.execute(
        """INSERT INTO sla_notifications(event_id,incident_id,work_order_id,department_id,
                    audience_key,tier,due_at,disposition)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(event_id) DO NOTHING""",
        (
            job["event_id"],
            event.incident_id,
            event.work_order_id,
            row["department_id"],
            event.audience_key,
            event.tier,
            row["due_at"],
            "DELIVERED" if current else "SUPERSEDED",
        ),
    )
    db.execute(
        """UPDATE outbox_events SET status='SENT',sent_at=now(),claim_token=NULL,claim_until=NULL
           WHERE event_id=%s""",
        (job["event_id"],),
    )


def dispatch(db, *, limit=100):
    with db.cursor(row_factory=dict_row) as cursor:
        jobs = cursor.execute(
            """SELECT * FROM outbox_events WHERE event_type=ANY(%s) AND status='PENDING'
               AND next_attempt_at<=now() ORDER BY created_at,event_id
               LIMIT %s FOR UPDATE SKIP LOCKED""",
            (list(EVENT_TYPES), limit),
        ).fetchall()
        count = 0
        for job in jobs:
            try:
                with cursor.connection.transaction():
                    deliver(cursor, job)
                count += 1
            except Exception as exc:  # noqa: BLE001 -- savepoint recovery keeps the event retryable
                logging.getLogger(__name__).warning(
                    "SLA inbox delivery failed for event %s (%s)",
                    job["event_id"],
                    type(exc).__name__,
                )
                cursor.execute(
                    """UPDATE outbox_events SET retry_count=retry_count+1,
                       status=CASE WHEN retry_count>=4 THEN 'FAILED' ELSE 'PENDING' END,
                       next_attempt_at=now()+interval '30 seconds' WHERE event_id=%s""",
                    (job["event_id"],),
                )
        return count
