"""Read real open-case shapes, then benchmark changes ONLY on synthetic copies.

No complaint text, addresses, identities, receipts or real answer values are copied.
Actual public tables are read under a read-only transaction; all writes target the
verifier's disposable schema. Supported V1 category shapes are used for V1→V4.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from workflow_checks.environment import LocalWorkflowLab
from workflow_checks.scenarios import upload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if os.getenv("NIVARAN_ALLOW_REMOTE_ACCEPTANCE") != "1":
        raise SystemExit("Explicit remote acceptance flag required")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/catalog"))
    from nivaran_catalog.safety_tripwire import alleges_misconduct

    dsn = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(dsn, row_factory=dict_row) as source:
        source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        rows = source.execute("""SELECT category_id,broad_location_taluka,taluka_id,submitted_at,
             responsible_department_id,sla_due_at,sensitive,identity_hiding,needs_location_triage,status,context_health,is_compound,
             human_review,routing_reason_code,privacy_mode,secondary_category_ids,ext_metadata,
             complaint_text,scrubbed_summary FROM public.grievances
             WHERE NOT is_historical AND status NOT IN ('RESOLVED','CLOSED') ORDER BY grievance_id""").fetchall()
    # Retain only rule inputs; never copy citizen text or real field answers.
    for row in rows:
        metadata = row.pop("ext_metadata") or {}
        if isinstance(metadata, str):
            metadata = json.loads(metadata)
        row["rule_context"] = {
            "misconduct": bool(metadata.get("misconduct"))
            or alleges_misconduct(
                row.pop("complaint_text") or row.pop("scrubbed_summary") or ""
            ),
            "fallback_reason": metadata.get("fallback_reason"),
        }
        row.pop("complaint_text", None)
        row.pop("scrubbed_summary", None)
    with LocalWorkflowLab(dsn, args.output, remote_schema=True, browser=False) as lab:
        selected = []
        with lab.connect() as db:
            supported = {
                r["category_id"]
                for r in db.execute(
                    "SELECT category_id FROM category_master"
                ).fetchall()
            }
            for row in rows:
                if row["category_id"] not in supported:
                    continue
                gid = "GRV-2099-" + str(len(selected) + 1).zfill(6)
                db.execute(
                    """INSERT INTO grievances(grievance_id,category_id,responsible_department_id,broad_location_taluka,
                   taluka_id,submitted_at,scrubbed_summary,complaint_text,status,sensitive,identity_hiding,needs_location_triage)
                   SELECT %s,category_id,responsible_department_id,%s,%s,%s,'Synthetic redacted policy benchmark',
                     'Synthetic redacted policy benchmark','IN_REVIEW',%s,%s,%s FROM category_master WHERE category_id=%s""",
                    (
                        gid,
                        row["broad_location_taluka"],
                        row["taluka_id"],
                        row["submitted_at"],
                        row["sensitive"],
                        row["identity_hiding"],
                        row["needs_location_triage"],
                        row["category_id"],
                    ),
                )
                db.execute(
                    """UPDATE grievances SET status=%s,context_health=%s,is_compound=%s,
                    human_review=%s,routing_reason_code=%s,privacy_mode=%s,
                    secondary_category_ids=%s,ext_metadata=%s WHERE grievance_id=%s""",
                    (
                        row["status"],
                        row["context_health"],
                        row["is_compound"],
                        row["human_review"],
                        row["routing_reason_code"],
                        row["privacy_mode"],
                        row["secondary_category_ids"],
                        Jsonb(row["rule_context"]),
                        gid,
                    ),
                )
                selected.append((gid, row))
        previous = None
        timings = []
        for version in ["V2", "V3", "V4"]:
            checked = upload(lab, version)
            began = time.perf_counter()
            result = lab.call(
                "POST",
                f"/api/officer/policies/{version}/activate",
                headers=lab.admin,
                json={
                    "checksum": checked["checksum"],
                    "expected_active_version": previous,
                },
            )
            timings.append(
                {
                    "version": version,
                    "milliseconds": round((time.perf_counter() - began) * 1000, 2),
                    "open_copies": len(selected),
                    "processed": result["application"]["processed"],
                }
            )
            previous = version
        differences = []
        with lab.connect() as db:
            for gid, original in selected:
                copy = db.execute(
                    "SELECT submitted_at,responsible_department_id,sla_due_at FROM grievances WHERE grievance_id=%s",
                    (gid,),
                ).fetchone()
                if any(
                    copy[k] != original[k]
                    for k in ["submitted_at", "responsible_department_id", "sla_due_at"]
                ):
                    differences.append(
                        {
                            "case": gid,
                            "fields": [
                                k
                                for k in [
                                    "submitted_at",
                                    "responsible_department_id",
                                    "sla_due_at",
                                ]
                                if copy[k] != original[k]
                            ],
                            "category": original["category_id"],
                            "location_triage": original["needs_location_triage"],
                        }
                    )
        summary = {
            "scope": "Synthetic redacted shapes only; actual public tables read-only",
            "source_open_rows": len(rows),
            "copied": len(selected),
            "excluded_non_v1_categories": len(rows) - len(selected),
            "timings": timings,
            "final_v4_route_date_mismatches": len(differences),
        }
        print(json.dumps({**summary, "differences": differences}))
        assert not differences
        lab.check(
            "Actual open-case shapes reevaluated under V2/V3/V4 only in isolated copies",
            **summary,
        )
        lab.report()


if __name__ == "__main__":
    main()
