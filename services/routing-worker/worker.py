"""Consume ROUTE_READY outbox rows and assign HUMAN_QUEUE or AI_LANE."""

from __future__ import annotations

import json
import logging
import os
import time

from enrichment_path import ensure_paths  # noqa: F401
from drafter import draft_once
from nivaran_catalog.provider import CatalogProvider, load_catalog_from_db
from nivaran_db.conn import DatabaseUnavailable, connect
from routing_policy import evaluate

logger = logging.getLogger("nivaran.routing")


def _route_rows(conn, rows) -> int:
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
        disputed = record.get("status") in {"DISPUTED", "REOPENED"}
        if record.get("routing_lane") and not disputed:
            conn.execute(
                "UPDATE outbox_events SET status = 'SENT', sent_at = NOW() WHERE event_id = %s",
                (event_id,),
            )
            processed += 1
            continue
        unmapped = (not record.get("taluka_id")) or bool(record.get("needs_location_triage"))
        decision = evaluate(
            catalog,
            category_id=record["category_id"],
            department_id=record["responsible_department_id"],
            status=record["status"],
            context_health=record.get("context_health"),
            is_compound=bool(record.get("is_compound")),
            unmapped_location=unmapped,
        )
        lane = decision.lane
        reason = decision.reason_code
        draft_note = None
        confidence = None
        complaint = record.get("complaint_text") or record.get("scrubbed_summary") or ""
        if lane == "AI_LANE":
            drafted = draft_once(
                complaint_text=complaint,
                precedent_count=len(record.get("precedent_ids") or []),
                auto_resolution_allowed=decision.auto_resolution_allowed,
            )
            lane = drafted.lane
            reason = drafted.reason_code
            draft_note = drafted.draft_note
            confidence = drafted.confidence
        if (
            record.get("incident_id")
            and not decision.locked
            and reason not in {"PROOF_REQUIRED", "LLM_TIMEOUT", "DEGRADED_VECTOR"}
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
                if sib_lane in {"AI_LANE", "HUMAN_QUEUE"}:
                    # PROOF_REQUIRED is per-ticket text/policy, never inherited.
                    if sib_reason == "PROOF_REQUIRED" and reason != "PROOF_REQUIRED":
                        pass
                    else:
                        lane = sib_lane
                        reason = sib_reason or reason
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
        conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
            VALUES ('AI_SYSTEM', 'AI_SYSTEM', 'comp3-router', 'comp3.routed', %s, %s, %s::jsonb)
            """,
            (gid, reason, json.dumps({"lane": lane, "draft_note": draft_note, "confidence": confidence})),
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
