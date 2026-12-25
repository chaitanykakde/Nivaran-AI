"""Consume ROUTE_READY outbox rows and assign HUMAN_QUEUE or AI_LANE."""

from __future__ import annotations

import json
import logging
import os
import time

from enrichment_path import ensure_paths  # noqa: F401
from drafter import draft_once
from nivaran_catalog.provider import CatalogProvider, load_catalog_from_db
from nivaran_db.conn import connect
from routing_policy import evaluate

logger = logging.getLogger("nivaran.routing")


def process_batch(limit: int = 20) -> int:
    processed = 0
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT event_id, payload
            FROM outbox_events
            WHERE event_type = 'ROUTE_READY' AND status = 'PENDING'
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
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
            decision = evaluate(
                catalog,
                category_id=record["category_id"],
                department_id=record["responsible_department_id"],
                status=record["status"],
                context_health=record.get("context_health"),
            )
            lane = decision.lane
            reason = decision.reason_code
            draft_note = None
            if lane == "AI_LANE":
                drafted = draft_once(
                    complaint_text=record.get("complaint_text") or record.get("scrubbed_summary") or "",
                    precedent_count=len(record.get("precedent_ids") or []),
                    auto_resolution_allowed=decision.auto_resolution_allowed,
                )
                lane = drafted.lane
                reason = drafted.reason_code
                draft_note = drafted.draft_note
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
                (gid, reason, json.dumps({"lane": lane, "draft_note": draft_note})),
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


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    once = os.environ.get("ROUTING_ONCE", "0") == "1"
    while True:
        n = process_batch()
        logger.info("routed %s events", n)
        if once:
            return 0
        time.sleep(float(os.environ.get("ROUTING_POLL_SECONDS", "2")))


if __name__ == "__main__":
    raise SystemExit(main())
