"""Transactional outbox dispatcher with sandbox and ANON relay guards."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for extra in (_ROOT / "packages" / "db", _ROOT / "packages" / "catalog", _ROOT / "services" / "workers"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from nivaran_db.conn import connect  # noqa: E402
from outbox import Notification, SafeOutbox  # noqa: E402
from citizen_email import dispatch_status_emails  # noqa: E402

logger = logging.getLogger("nivaran.outbox")

# CITIZEN_NOTIFY / DEPT_DISPATCH come from the resolution layer and officer
# forwarding; NOTIFY_* come from the router. All share the same sandbox guard.
DEPARTMENT_EVENT_TYPES = frozenset({"NOTIFY_DEPARTMENT", "DEPT_DISPATCH"})
DISPATCH_EVENT_TYPES = ("NOTIFY_CITIZEN", "CITIZEN_NOTIFY", "NOTIFY_DEPARTMENT", "DEPT_DISPATCH")


def relay_route_ready(limit: int = 20) -> int:
    """Publish PENDING ROUTE_READY rows to SQS route.ready. Routing marks SENT."""
    queue_url = os.environ.get("SQS_ROUTE_READY_URL")
    if not queue_url:
        return 0
    import boto3

    client = boto3.client("sqs", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
    relayed = 0
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT event_id, payload, idempotency_key
            FROM outbox_events
            WHERE status = 'PENDING'
              AND event_type = 'ROUTE_READY'
              AND relayed_at IS NULL
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
        for event_id, payload, idem in rows:
            body = payload if isinstance(payload, str) else json.dumps(payload)
            client.send_message(
                QueueUrl=queue_url,
                MessageBody=body,
                MessageAttributes={
                    "idempotency_key": {"DataType": "String", "StringValue": str(idem)},
                },
            )
            conn.execute(
                "UPDATE outbox_events SET relayed_at = NOW() WHERE event_id = %s",
                (event_id,),
            )
            relayed += 1
    return relayed


def relay_grievance_submissions(limit: int = 20) -> int:
    """Send committed intake events. A broker failure leaves the event retryable."""
    queue_url = os.environ.get("NIVARAN_SQS_URL") or os.environ.get("SQS_GRIEVANCE_SUBMITTED_URL")
    if not queue_url:
        return 0
    import boto3

    client = boto3.client("sqs", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
    sent = 0
    with connect() as conn:
        rows = conn.execute(
            """SELECT event_id, payload FROM outbox_events
               WHERE event_type = 'grievance.submitted' AND status = 'PENDING'
                 AND next_attempt_at <= NOW()
               ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED""",
            (limit,),
        ).fetchall()
        for event_id, payload in rows:
            body = payload if isinstance(payload, str) else json.dumps(payload)
            try:
                client.send_message(QueueUrl=queue_url, MessageBody=body)
            except Exception:
                logger.exception("Submission relay failed for event %s", event_id)
                conn.execute(
                    """UPDATE outbox_events SET retry_count = retry_count + 1,
                       next_attempt_at = NOW() + INTERVAL '30 seconds' WHERE event_id = %s""",
                    (event_id,),
                )
                continue
            conn.execute(
                "UPDATE outbox_events SET status = 'SENT', sent_at = NOW() WHERE event_id = %s",
                (event_id,),
            )
            sent += 1
    return sent


def dispatch_batch(limit: int = 20, outbox: SafeOutbox | None = None) -> int:
    outbox = outbox or SafeOutbox()
    sent = 0
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT event_id, event_type, aggregate_id, payload, idempotency_key
            FROM outbox_events
            WHERE status = 'PENDING'
              AND event_type = ANY(%s)
              AND next_attempt_at <= NOW()
            ORDER BY next_attempt_at
            FOR UPDATE SKIP LOCKED
            LIMIT %s
            """,
            (list(DISPATCH_EVENT_TYPES), limit),
        ).fetchall()
        for event_id, event_type, aggregate_id, payload, idem in rows:
            data = payload if isinstance(payload, dict) else json.loads(payload)
            gid = data.get("grievance_id") or aggregate_id
            g = conn.execute(
                """
                SELECT responsible_department_id, identity_hiding, anon_relay_token
                FROM grievances WHERE grievance_id = %s
                """,
                (gid,),
            ).fetchone()
            if g is None:
                conn.execute(
                    "UPDATE outbox_events SET status='FAILED', retry_count=retry_count+1 WHERE event_id=%s",
                    (event_id,),
                )
                continue
            dept_id = g[0] if not isinstance(g, dict) else g["responsible_department_id"]
            if event_type in DEPARTMENT_EVENT_TYPES:
                # A forward goes to the department named on the work order.
                dept_id = data.get("department_id") or dept_id
            identity_hiding = g[1] if not isinstance(g, dict) else g["identity_hiding"]
            relay = g[2] if not isinstance(g, dict) else g["anon_relay_token"]
            real = conn.execute(
                "SELECT is_real_contact FROM department_directory WHERE department_id = %s",
                (dept_id,),
            ).fetchone()
            is_real = bool(real[0] if real and not isinstance(real, dict) else (real or {}).get("is_real_contact"))
            body = "masked relay" if identity_hiding else "scrubbed update"
            if identity_hiding and not (relay or "").startswith("ANON-"):
                is_real = False  # fail closed: never send identity-hiding without ANON token
            result = outbox.dispatch(
                Notification(
                    grievance_id=str(gid),
                    department_id=str(dept_id),
                    channel="webhook",
                    subject=f"{event_type} {gid}",
                    body=body,
                ),
                is_real_contact=is_real,
            )
            conn.execute(
                "UPDATE outbox_events SET status='SENT', sent_at=NOW() WHERE event_id=%s AND idempotency_key=%s",
                (event_id, idem),
            )
            conn.execute(
                """
                INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
                VALUES ('SYSTEM_WORKER', 'SYSTEM_WORKER', 'outbox-dispatcher', 'outbox.dispatched', %s, %s, %s::jsonb)
                """,
                (gid, "DELIVERED" if result.delivered else ("SANDBOXED" if result.sandboxed else "RECORDED_ONLY"), json.dumps({**result.as_meta(), "event_type": event_type})),
            )
            sent += 1
    return sent


def relay_ai_audits(limit: int = 20) -> int:
    from nivaran_catalog.tracing import record_span, tracing_enabled

    if not tracing_enabled():
        return 0
    sent = 0
    with connect() as conn:
        rows = conn.execute(
            """SELECT event_id, payload FROM outbox_events
               WHERE event_type = 'AI_AUDIT_TRACE' AND status = 'PENDING'
                 AND next_attempt_at <= NOW()
               ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED""",
            (limit,),
        ).fetchall()
        for event_id, payload in rows:
            # The trigger supplies only controlled labels and the five-field projection.
            delivered = record_span(
                payload["trace_ref"], "audit.ai_system",
                output=payload["audit"], metadata={"action": payload["action"]},
            )
            if delivered:
                conn.execute("UPDATE outbox_events SET status = 'SENT', sent_at = NOW() WHERE event_id = %s", (event_id,))
                sent += 1
            else:
                conn.execute(
                    """UPDATE outbox_events SET retry_count = retry_count + 1,
                       next_attempt_at = NOW() + INTERVAL '1 minute' WHERE event_id = %s""",
                    (event_id,),
                )
    return sent


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    once = os.environ.get("OUTBOX_ONCE", "0") == "1"
    while True:
        submissions = relay_grievance_submissions()
        relayed = relay_route_ready()
        n = dispatch_batch()
        from services.tools.escalation_notifications import dispatch
        with connect() as db:
            n += dispatch(db)
            from services.tools import sla_notifications
            n += sla_notifications.dispatch(db)
            from services.tools import reminders
            n += reminders.dispatch(db)
        audit_count = relay_ai_audits()
        if os.environ.get('CITIZEN_EMAIL_ENABLED') == '1':
            with connect() as conn:
                n += dispatch_status_emails(conn)
        logger.info("relayed %s submissions, %s route events, %s notifications and %s audits", submissions, relayed, n, audit_count)
        if once:
            return 0
        time.sleep(float(os.environ.get("OUTBOX_POLL_SECONDS", "2")))


if __name__ == "__main__":
    raise SystemExit(main())
