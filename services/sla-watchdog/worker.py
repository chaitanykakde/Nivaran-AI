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


def flag_at_risk(conn, limit: int = 100, *, grievance_id: str | None = None) -> int:
    """Persist an officer-visible warning once per case and deadline."""
    rows = conn.execute(
        """
        SELECT g.grievance_id, g.sla_due_at,
               EXTRACT(EPOCH FROM g.sla_due_at - NOW()) / 3600 AS remaining_hours,
               history.sample_count, history.typical_hours,
               CASE WHEN history.sample_count >= 2
                         AND history.typical_hours * INTERVAL '1 hour' > g.sla_due_at - NOW()
                    THEN 'HISTORICAL_DURATION' ELSE 'DEADLINE_WINDOW' END AS rule
        FROM grievances g
        LEFT JOIN LATERAL (
            SELECT COUNT(*) AS sample_count,
                   percentile_cont(0.5) WITHIN GROUP (
                       ORDER BY EXTRACT(EPOCH FROM p.resolved_at - p.submitted_at) / 3600
                   ) AS typical_hours
            FROM grievances p
            WHERE p.grievance_id = ANY(g.precedent_ids)
              AND p.resolved_at > p.submitted_at
              AND p.status IN ('RESOLVED', 'CLOSED')
              AND NOT p.sensitive AND NOT p.identity_hiding AND NOT p.precedent_excluded
        ) history ON TRUE
        WHERE NOT g.is_historical
          AND (%s::text IS NULL OR g.grievance_id = %s)
          AND g.status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK')
          AND g.sla_due_at > NOW()
          AND g.sla_due_at <= NOW() + INTERVAL '48 hours'
          AND (
              g.sla_due_at <= NOW() + LEAST(
                  INTERVAL '24 hours', GREATEST(
                      INTERVAL '1 hour', (g.sla_due_at - g.submitted_at) / 4
                  )
              )
              OR (history.sample_count >= 2
                  AND history.typical_hours * INTERVAL '1 hour' > g.sla_due_at - NOW())
          )
          AND (
              g.ext_metadata->'sla_risk'->>'deadline_key' IS DISTINCT FROM
              EXTRACT(EPOCH FROM g.sla_due_at)::text
          )
        ORDER BY g.sla_due_at
        LIMIT %s FOR UPDATE OF g SKIP LOCKED
        """,
        (grievance_id, grievance_id, limit),
    ).fetchall()
    for gid, due_at, remaining_hours, sample_count, typical_hours, rule in rows:
        alert = {
            "due_at": due_at.isoformat(),
            "remaining_hours": round(float(remaining_hours), 2),
            "sample_count": sample_count,
            "typical_hours": round(float(typical_hours), 2) if typical_hours is not None else None,
            "rule": rule,
        }
        conn.execute(
            """UPDATE grievances SET ext_metadata = jsonb_set(
                   COALESCE(ext_metadata, '{}'::jsonb), '{sla_risk}',
                   %s::jsonb || jsonb_build_object('deadline_key', EXTRACT(EPOCH FROM sla_due_at)::text)
               ), updated_at = NOW() WHERE grievance_id = %s""",
            (json.dumps(alert), gid),
        )
        conn.execute(
            """INSERT INTO audit_logs
               (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
               VALUES ('SYSTEM_WORKER', 'SYSTEM_WORKER', 'sla-watchdog',
                       'sla.at_risk', %s, 'SLA_AT_RISK', %s::jsonb)""",
            (gid, json.dumps(alert)),
        )
    return len(rows)


from nivaran_catalog.usage import timed_stage


@timed_stage("SLA_WATCHDOG")
def scan_once() -> int:
    from services.tools.escalation import enabled as escalation_enabled, scan
    from services.tools import reminders
    reminded=0
    if reminders.enabled():
        with connect() as db:
            reminded=reminders.scan(db)
    escalated = reminded
    if escalation_enabled():
        with connect() as db:
            escalated += scan(db)
    if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
        from psycopg.rows import dict_row
        from services.tools.handoffs import scan_handoffs
        from services.tools.sla import scan_orders

        with connect() as conn:
            conn.row_factory = dict_row
            return escalated + scan_handoffs(conn) + scan_orders(conn)
    marked = 0
    with connect() as conn:
        at_risk = flag_at_risk(conn)
        if at_risk:
            logger.info("sla cases at risk %s", at_risk)
        rows = conn.execute(
            """
            SELECT grievance_id
            FROM grievances
            WHERE is_historical = FALSE
              AND status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK')
              AND sla_due_at IS NOT NULL
              AND sla_due_at < NOW()
              AND sla_breached = FALSE
            ORDER BY sla_due_at
            LIMIT 100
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
                    json.dumps({"grievance_id": gid, "template": "SLA_BREACH"}),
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
    return marked + escalated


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
