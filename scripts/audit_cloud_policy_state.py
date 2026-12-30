"""Read-only consistency audit of actual application cases; no complaint text output."""

import json
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (
    ROOT,
    ROOT / "packages/db",
    ROOT / "packages/catalog",
    ROOT / "packages/contracts",
    ROOT / "services/api",
):
    sys.path.insert(0, str(p))
from nivaran_catalog import live_policy
from nivaran_db.conn import connect
from psycopg.rows import dict_row


def main():
    started = time.perf_counter()
    counts = Counter()
    differences = []
    with connect() as db:
        db.row_factory = dict_row
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        engine = live_policy.current(db)
        if engine is None:
            raise RuntimeError("No managed active policy")
        rows = db.execute(
            "SELECT * FROM grievances WHERE NOT is_historical AND status NOT IN ('RESOLVED','CLOSED') ORDER BY grievance_id"
        ).fetchall()
        totals = db.execute(
            "SELECT status,count(*) n FROM grievances WHERE NOT is_historical GROUP BY status"
        ).fetchall()
        for row in rows:
            decision = live_policy.assess(engine, row)
            counts["open_cases_audited"] += 1
            meta = live_policy.metadata(row)
            changed = []
            if meta.get("policy_version") != engine.version:
                changed.append("policy_version")
            if row["responsible_department_id"] != decision.department_id:
                changed.append("department")
            if row["sla_due_at"] != decision.sla_due_at:
                changed.append("deadline")
            if decision.mask_identity and row["privacy_mode"] != "MASKED_RELAY":
                changed.append("privacy")
            if decision.requires_review and not row["human_review"]:
                changed.append("review_flag")
            if decision.field_errors:
                counts["needs_policy_answers"] += 1
            if row["sla_due_at"] and row["sla_due_at"] < datetime.now(UTC):
                counts["service_overdue"] += 1
            if changed:
                for field in changed:
                    counts["mismatch_" + field] += 1
                differences.append(
                    {"grievance_id": row["grievance_id"], "fields": changed}
                )
        owner = db.execute("""SELECT count(*) n FROM escalation_owners o JOIN officer_accounts a ON a.user_id=o.user_id
                  WHERE a.is_active AND a.role='OFFICER' AND a.department_id=o.department_id AND a.department_level=o.level""").fetchone()[
            "n"
        ]
        states = db.execute(
            "SELECT level,intervention_required,count(*) n FROM case_escalations GROUP BY level,intervention_required"
        ).fetchall()
        jobs = db.execute(
            "SELECT event_type,status,count(*) n FROM outbox_events WHERE status IN ('PENDING','PROCESSING','FAILED') GROUP BY event_type,status ORDER BY event_type,status"
        ).fetchall()
        timing = []
        for _ in range(5):
            began = time.perf_counter()
            db.execute("SELECT version FROM policy_active WHERE singleton").fetchone()
            timing.append(round((time.perf_counter() - began) * 1000, 2))
    print(
        json.dumps(
            {
                "scope": "Actual application database, repeatable-read read-only audit; no case text, answers or identities exported",
                "policy": engine.version,
                "counts": dict(counts),
                "mismatches": differences,
                "live_status_counts": totals,
                "mapped_roles": owner,
                "escalation_state_counts": states,
                "outbox_backlog": jobs,
                "active_policy_read_ms": timing,
                "audit_ms": round((time.perf_counter() - started) * 1000, 2),
            },
            default=str,
        )
    )


if __name__ == "__main__":
    main()
