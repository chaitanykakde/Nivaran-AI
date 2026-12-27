"""Read-only incident dependency probe. Emit counts, never case identifiers."""
from __future__ import annotations

import argparse
import json
import os
from urllib.request import urlopen

import psycopg
from psycopg.rows import dict_row


def inspect_database(dsn: str) -> dict:
    with psycopg.connect(dsn, connect_timeout=4, row_factory=dict_row) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout='4s'")
        schema = db.execute(
            """SELECT to_regclass('incident_agent_memory') IS NOT NULL
                      AND to_regclass('work_order_submissions') IS NOT NULL
                      AND to_regclass('sla_alert_log') IS NOT NULL AS ready"""
        ).fetchone()["ready"]
        if not schema:
            return {"schema_ready":False,"queues":[]}
        queues = db.execute(
            """SELECT event_type, count(*) FILTER (WHERE status='FAILED') AS failed,
                      count(*) FILTER (WHERE status='PENDING') AS pending,
                      coalesce(max(extract(epoch FROM now()-created_at))
                        FILTER (WHERE status='PENDING' AND next_attempt_at<=now()),0)::int AS oldest_due_seconds
               FROM outbox_events WHERE event_type IN ('INCIDENT_PLANNER_REQUESTED','WORK_ORDER_SUBMITTED')
               GROUP BY event_type ORDER BY event_type"""
        ).fetchall()
        return {"schema_ready":True,"queues":queues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", required=True, help="Backend base URL")
    parser.add_argument("--max-queue-age", type=int, default=300)
    args = parser.parse_args()
    report = {"api_ready":False,"schema_ready":False,"queues":[]}
    try:
        with urlopen(args.api.rstrip("/")+"/health",timeout=4) as response:
            report["api_ready"] = json.load(response).get("status")=="ok"
    except (OSError, ValueError):
        pass
    try:
        report.update(inspect_database(os.environ["DATABASE_URL"]))
    except (KeyError, psycopg.Error):
        pass
    report["ready"] = report["api_ready"] and report["schema_ready"] and all(
        not queue["failed"] and queue["oldest_due_seconds"]<=args.max_queue_age for queue in report["queues"]
    )
    print(json.dumps(report))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
