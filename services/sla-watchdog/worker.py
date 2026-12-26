"""Per-#GRV SLA watchdog. Flags and escalates to HUMAN_QUEUE. Never closes tickets."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "packages" / "db") not in sys.path:
    sys.path.insert(0, str(_ROOT / "packages" / "db"))

from nivaran_db.conn import connect  # noqa: E402

logger = logging.getLogger("nivaran.sla")


def scan_once() -> int:
    marked = 0
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT grievance_id
            FROM grievances
            WHERE is_historical = FALSE
              AND status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK')
              AND sla_due_at IS NOT NULL
              AND sla_due_at < NOW()
              AND sla_breached = FALSE
            FOR UPDATE SKIP LOCKED
            """
        ).fetchall()
        for (gid,) in rows:
            conn.execute(
                """
                UPDATE grievances
                SET sla_breached = TRUE,
                    -- Keep an existing human reason (policy lock, dispute...); only AI cases move.
                    routing_reason_code = CASE
                        WHEN routing_lane = 'HUMAN_QUEUE' AND routing_reason_code IS NOT NULL
                        THEN routing_reason_code ELSE 'SLA_BREACH' END,
                    routing_lane = 'HUMAN_QUEUE',
                    human_review = TRUE,
                    solver_path = CASE WHEN solver_path IS NULL THEN NULL ELSE 'HUMAN' END,
                    priority = CASE WHEN priority IN ('LOW', 'MEDIUM') THEN 'HIGH' ELSE priority END,
                    updated_at = NOW()
                WHERE grievance_id = %s
                """,
                (gid,),
            )
            conn.execute(
                """
                INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
                VALUES (%s, 'CITIZEN_NOTIFY', 'GRIEVANCE', %s, %s::jsonb)
                ON CONFLICT (idempotency_key) DO NOTHING
                """,
                (
                    f"notify:{gid}:SLA_BREACH",
                    gid,
                    json.dumps({"grievance_id": gid, "template": "SLA_NEAR_BREACH"}),
                ),
            )
            conn.execute(
                """
                INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
                VALUES ('SYSTEM_WORKER', 'SYSTEM_WORKER', 'sla-watchdog', 'sla.breached', %s, 'SLA_BREACH', '{}'::jsonb)
                """,
                (gid,),
            )
            marked += 1
    return marked


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    once = os.environ.get("SLA_ONCE", "0") == "1"
    while True:
        n = scan_once()
        logger.info("sla breaches marked %s", n)
        if once:
            return 0
        time.sleep(float(os.environ.get("SLA_POLL_SECONDS", "30")))


if __name__ == "__main__":
    raise SystemExit(main())
