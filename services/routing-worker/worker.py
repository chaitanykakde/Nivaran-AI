"""Consume ROUTE_READY outbox rows and assign HUMAN_QUEUE or AI_LANE."""

from __future__ import annotations

import json
import logging
import os
import time

from enrichment_path import ensure_paths  # noqa: F401
from drafter import proof_required_deterministic
from nivaran_catalog.provider import CatalogProvider, load_catalog_from_db
from nivaran_catalog.safety_tripwire import alleges_misconduct
from nivaran_catalog.tracing import record_span
from nivaran_db.conn import DatabaseUnavailable, connect
from routing_policy import evaluate

logger = logging.getLogger("nivaran.routing")


_NON_INHERITABLE_REASONS: frozenset[str] = frozenset(
    {
        "LOW_CONFIDENCE",
        "PROOF_REQUIRED",
        "DISPUTE_REOPEN",
        "LLM_TIMEOUT",
        "DEGRADED_VECTOR",
        "UNMAPPED_LOCATION_TRIAGE",
        "MULTI_DEPT_COORDINATION",
        "MISCONDUCT_ALLEGATION",
        "POLICY_LOCK_SENSITIVE",
        "POLICY_LOCK_IDENTITY",
        "POLICY_LOCK_AUTO_OFF",
        "POLICY_LOCK_D020",
        "D020_FALLBACK",
        "ESCALATED",
        "SLA_BREACH",
        "HUMAN_CLOSE_REQUIRED",
        "PARTIAL_SATISFACTION",
        "LLM_UNAVAILABLE",
        "AUTO_RESOLUTION_DISALLOWED",
        "DEGRADED_POLICY",
    }
)


def inherit_sibling_lane(
    lane: str, reason: str, sibling_lane: str | None, sibling_reason: str | None
) -> tuple[str, str]:
    """Follow an incident sibling into HUMAN_QUEUE, never out of it.

    Escalation is one-way: a ticket that earned HUMAN_QUEUE on its own stays
    there, and an AI_LANE ticket keeps its own reason code. Reasons that belong
    to one ticket only (dispute, SLA breach, low confidence...) do not spread.
    """
    if lane != "AI_LANE" or sibling_lane != "HUMAN_QUEUE":
        return lane, reason
    if not sibling_reason or sibling_reason in _NON_INHERITABLE_REASONS:
        return lane, reason
    return "HUMAN_QUEUE", sibling_reason


def _route_rows(conn, rows) -> int:
    from nivaran_catalog import live_policy
    live_policy.current(conn,lock=True)
    processed = 0
    catalog = CatalogProvider(db_loader=lambda: load_catalog_from_db(conn), ttl_seconds=15)
    for event_id, payload in rows:
        data = payload if isinstance(payload, dict) else json.loads(payload)
        gid = data["grievance_id"]
        grievance = conn.execute(
            "SELECT * FROM grievances WHERE grievance_id = %s", (gid,)
        ).fetchone()
        if grievance is None:
            conn.execute(
                "UPDATE outbox_events SET status = 'FAILED', retry_count = retry_count + 1 WHERE event_id = %s",
                (event_id,),
            )
            continue
        record = grievance if isinstance(grievance, dict) else None
        if record is None:
            cols = [d.name for d in conn.execute("SELECT * FROM grievances LIMIT 0").description]
            record = dict(zip(cols, grievance))
        incident_mode = os.getenv("NIVARAN_INCIDENT_DESKS") == "1"
        incident = None
        if incident_mode and record.get("incident_id"):
            incident = conn.execute(
                """SELECT routing_lane,ai_taken_over_at FROM incidents
                   WHERE incident_id=%s FOR UPDATE""", (record["incident_id"],),
            ).fetchone()
            record = conn.execute("SELECT * FROM grievances WHERE grievance_id=%s FOR UPDATE",(gid,)).fetchone()
            if not isinstance(record, dict):
                cols = [d.name for d in conn.execute("SELECT * FROM grievances LIMIT 0").description]
                record = dict(zip(cols, record))
        if incident_mode and record.get("incident_id") and os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
            from psycopg.rows import dict_row
            from services.tools.policy import inherit_work_stage, route

            with conn.cursor(row_factory=dict_row) as cursor:
                parent = cursor.execute(
                    "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (record["incident_id"],),
                ).fetchone()
                routed = True
                if parent:
                    if parent["status"] in ("OPEN", "IN_REVIEW", "REOPENED"):
                        routed = route(cursor, parent)
                    else:
                        inherit_work_stage(cursor, parent)
                if routed:
                    cursor.execute("UPDATE outbox_events SET status='SENT',sent_at=now() WHERE event_id=%s", (event_id,))
                    processed += 1
            continue
        disputed = record.get("status") in {"DISPUTED", "REOPENED"}
        if record.get("routing_lane") and not disputed and not data.get("policy_version"):
            conn.execute(
                "UPDATE outbox_events SET status = 'SENT', sent_at = NOW() WHERE event_id = %s",
                (event_id,),
            )
            processed += 1
            continue
        unmapped = (not record.get("taluka_id")) or bool(record.get("needs_location_triage"))
        meta = record.get("ext_metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        complaint = record.get("complaint_text") or record.get("scrubbed_summary") or ""
        decision = evaluate(
            catalog,
            category_id=record["category_id"],
            department_id=record["responsible_department_id"],
            status=record["status"],
            context_health=record.get("context_health"),
            is_compound=bool(record.get("is_compound")),
            unmapped_location=unmapped,
            secondary_category_ids=list(record.get("secondary_category_ids") or []),
            misconduct=bool(meta.get("misconduct")) or alleges_misconduct(complaint),
        )
        from services.tools.policy_runtime import overlay_routing
        decision = overlay_routing(conn,record,decision)
        lane = decision.lane
        reason = decision.reason_code
        confidence = record.get("intake_confidence")
        if lane == "AI_LANE":
            if proof_required_deterministic(complaint_text=complaint):
                lane, reason = "HUMAN_QUEUE", "PROOF_REQUIRED"
            elif str(confidence or "").upper() == "LOW":
                lane, reason = "HUMAN_QUEUE", "LOW_CONFIDENCE"
            elif meta.get("department_assignment_pending"):
                approved = os.environ.get("DEMO_RESOLUTION_ENABLED") == "1" and conn.execute(
                    "SELECT 1 FROM demo_resolution_authorizations WHERE grievance_id = %s",
                    (gid,),
                ).fetchone()
                if not approved:
                    lane, reason = "HUMAN_QUEUE", "HUMAN_ACTION_REQUIRED"
        if (
            record.get("incident_id")
            and not decision.locked
            and lane == "AI_LANE"
            and not record.get("sensitive")
            and not record.get("identity_hiding")
        ):
            sibling = conn.execute(
                """
                SELECT routing_lane, routing_reason_code
                FROM grievances
                WHERE incident_id = %s
                  AND grievance_id <> %s
                  AND routing_lane IS NOT NULL
                  AND status NOT IN ('DISPUTED', 'REOPENED')
                  AND sensitive = FALSE
                  AND identity_hiding = FALSE
                ORDER BY submitted_at ASC
                LIMIT 1
                """,
                (record["incident_id"], gid),
            ).fetchone()
            if sibling is not None:
                sib_lane = sibling[0] if not isinstance(sibling, dict) else sibling["routing_lane"]
                sib_reason = sibling[1] if not isinstance(sibling, dict) else sibling["routing_reason_code"]
                lane, reason = inherit_sibling_lane(lane, reason, sib_lane, sib_reason)
        conn.execute(
            """
            UPDATE grievances
            SET routing_lane = %s, routing_reason_code = %s,
                status = CASE WHEN status = 'SUBMITTED' THEN 'IN_REVIEW' ELSE status END,
                updated_at = NOW()
            WHERE grievance_id = %s
            """,
            (lane, reason, gid),
        )
        if incident_mode and incident:
            parent_lane, taken_over = (
                (incident["routing_lane"],incident["ai_taken_over_at"])
                if isinstance(incident,dict) else incident
            )
            if parent_lane=="HUMAN_QUEUE" or taken_over:
                lane,reason="HUMAN_QUEUE","INCIDENT_HUMAN_REVIEW"
            sibling_state=conn.execute(
                """SELECT bool_or(routing_lane='HUMAN_QUEUE' OR sensitive OR identity_hiding
                           OR needs_location_triage OR status IN ('DISPUTED','REOPENED')) AS human,
                          bool_and(routing_lane IS NOT DISTINCT FROM 'AI_LANE') AS all_ai,count(*) AS n
                   FROM grievances WHERE incident_id=%s AND NOT is_historical""",(record["incident_id"],),
            ).fetchone()
            human,all_ai,count = tuple(sibling_state.values()) if isinstance(sibling_state,dict) else sibling_state
            if human or lane=="HUMAN_QUEUE" or count>1:
                if lane!="HUMAN_QUEUE":
                    reason="INCIDENT_HUMAN_REVIEW"
                lane="HUMAN_QUEUE"
                conn.execute(
                    """UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true,
                       routing_reason_code=COALESCE(routing_reason_code,%s),
                       status=CASE WHEN status='SUBMITTED' THEN 'IN_REVIEW' ELSE status END
                       WHERE incident_id=%s AND NOT is_historical""",(reason,record["incident_id"]),
                )
                conn.execute("UPDATE grievances SET routing_reason_code=%s WHERE grievance_id=%s",(reason,gid))
            elif not all_ai:
                lane=None
            conn.execute(
                "UPDATE incidents SET routing_lane=%s,provisional=false,updated_at=now() WHERE incident_id=%s",
                (lane,record["incident_id"]),
            )
        conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
            VALUES ('AI_SYSTEM', 'AI_SYSTEM', 'comp3-router', 'comp3.routed', %s, %s, %s::jsonb)
            """,
            (gid, reason, json.dumps({"lane": lane, "confidence": confidence})),
        )
        record_span(
            str(record.get("draft_id") or gid),
            "routing.decide",
            input={"category_id": record["category_id"], "context_health": record.get("context_health")},
            output={"lane": lane, "reason_code": reason, "confidence": confidence},
            metadata={"policy_locked": decision.locked, "policy_reasons": decision.reasons},
            sensitive=bool(decision.sensitive or decision.identity_hiding),
            grievance_id=gid,
        )
        conn.execute(
            """
            INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
            VALUES (%s, 'NOTIFY_CITIZEN', 'GRIEVANCE', %s, %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (
                f"notify:{gid}:routed",
                gid,
                json.dumps({"grievance_id": gid, "lane": lane, "reason_code": reason}),
            ),
        )
        conn.execute(
            "UPDATE outbox_events SET status = 'SENT', sent_at = NOW() WHERE event_id = %s",
            (event_id,),
        )
        processed += 1
    return processed


def process_sqs_batch(limit: int = 10) -> int:
    queue_url = os.environ.get("SQS_ROUTE_READY_URL")
    if not queue_url:
        return 0
    import boto3

    client = boto3.client("sqs", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
    resp = client.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=min(max(limit, 1), 10),
        WaitTimeSeconds=5,
        VisibilityTimeout=60,
    )
    messages = resp.get("Messages") or []
    if not messages:
        return 0
    processed = 0
    with connect() as conn:
        for message in messages:
            payload = json.loads(message["Body"])
            gid = payload["grievance_id"]
            row = conn.execute(
                """
                SELECT event_id, payload FROM outbox_events
                WHERE event_type = 'ROUTE_READY' AND aggregate_id = %s
                ORDER BY created_at DESC LIMIT 1
                """,
                (gid,),
            ).fetchone()
            if row is None:
                client.delete_message(QueueUrl=queue_url, ReceiptHandle=message["ReceiptHandle"])
                continue
            event_id = row[0] if not isinstance(row, dict) else row["event_id"]
            body = row[1] if not isinstance(row, dict) else row["payload"]
            _route_rows(conn, [(event_id, body)])
            client.delete_message(QueueUrl=queue_url, ReceiptHandle=message["ReceiptHandle"])
            processed += 1
    return processed


def process_batch(limit: int = 20) -> int:
    processed = 0
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT event_id, payload
            FROM outbox_events
            WHERE event_type = 'ROUTE_READY' AND status = 'PENDING'
              AND (relayed_at IS NULL OR relayed_at < NOW() - INTERVAL '30 seconds')
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
        processed = _route_rows(conn, rows)
    return processed


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    once = os.environ.get("ROUTING_ONCE", "0") == "1"
    while True:
        try:
            n = process_sqs_batch()
            recovered = process_batch()
        except DatabaseUnavailable:
            logger.exception("database unavailable; SQS messages left unacked")
            if once:
                return 1
            time.sleep(float(os.environ.get("ROUTING_POLL_SECONDS", "2")))
            continue
        logger.info("routed sqs=%s recovered=%s", n, recovered)
        if once:
            return 0
        if n == 0 and recovered == 0:
            time.sleep(float(os.environ.get("ROUTING_POLL_SECONDS", "2")))


if __name__ == "__main__":
    raise SystemExit(main())
