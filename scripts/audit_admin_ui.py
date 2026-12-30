"""Capture admin routes against a disposable local API/database, never cloud data."""

import argparse
import json
import subprocess
from pathlib import Path

from workflow_checks.environment import ROOT, LocalWorkflowLab
from workflow_checks.scenarios import confirm, start, upload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--output", type=Path, default=Path(".local/admin-ui-audit"))
    parser.add_argument("--label", default="current")
    args = parser.parse_args()
    with LocalWorkflowLab(args.database_url, args.output, browser=True) as lab:
        previous = None
        for version in ["V2", "V3", "V4"]:
            staged = upload(lab, version)
            lab.call(
                "POST",
                f"/api/officer/policies/{version}/activate",
                headers=lab.admin,
                json={
                    "checksum": staged["checksum"],
                    "expected_active_version": previous,
                },
            )
            previous = version
        draft = start(
            lab,
            "Water supply is irregular at Municipal School main entrance in Loha taluka. Please restore water supply.",
        )
        receipt = confirm(
            lab,
            draft,
            {"impact": "street", "landmark": "Municipal School main entrance"},
        )
        gid = receipt["grievance_id"]
        lab.enrich(gid)
        with lab.connect() as db:
            parent = db.execute(
                "SELECT incident_id FROM grievances WHERE grievance_id=%s", (gid,)
            ).fetchone()["incident_id"]
            row = db.execute(
                "UPDATE incidents SET routing_lane='HUMAN_QUEUE',status='IN_REVIEW' WHERE incident_id=%s RETURNING incident_code",
                (parent,),
            ).fetchone()
        order = lab.call(
            "POST",
            f"/api/officer/incidents/{row['incident_code']}/dispatch",
            headers=lab.central,
            json={
                "department_id": "D002",
                "instructions": "Inspect valve, restore the supply and document the pressure test.",
            },
        )["orders"][0]
        lab.portals("V4")
        subjects = []
        for username in [
            "resolver",
            "superadmin",
            "officer.d002",
            "supervisor.d002",
            "senior.d002",
        ]:
            password = getattr(lab, "staff_passwords", {}).get(username, lab.password)
            response = lab.http.post(
                "/api/officer/login", json={"username": username, "password": password}
            )
            response.raise_for_status()
            subjects.append(response.json())
        config = {
            "admin": lab.frontend_urls["admin"],
            "api": lab.url,
            "subjects": subjects,
            "grievance": gid,
            "incident": row["incident_code"],
            "order": str(order["id"]),
            "output": str(args.output.resolve() / args.label),
            "label": args.label,
        }
        subprocess.run(
            ["node", str(ROOT / "scripts/workflow_checks/admin_audit.mjs")],
            input=json.dumps(config),
            text=True,
            check=True,
            cwd=ROOT,
            env=lab.env,
        )
        lab.check(
            "All reachable admin routes captured at desktop/mobile with live local API and database"
        )
        lab.report()


if __name__ == "__main__":
    main()
