"""Run scoped hackathon release checks against synthetic cases only."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]


def worker(path: str, name: str):
    directory = ROOT / "services" / path
    sys.path.insert(0, str(directory))
    spec = importlib.util.spec_from_file_location(name, directory / "worker.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run() -> dict:
    import psycopg
    from psycopg.rows import dict_row
    from nivaran_db.conn import dsn_from_env

    router = worker("routing-worker", "demo_routing")
    resolver = worker("resolution-worker", "demo_resolution")
    sla = worker("sla-watchdog", "demo_sla")
    sys.path.insert(0, str(ROOT / "services" / "api"))
    from guards.officer_auth import OfficerPrincipal, issue_token

    run_id = uuid4().hex[:10]
    os.environ["DEMO_RESOLUTION_ENABLED"] = "1"
    header = {"Authorization": f"Bearer {issue_token(OfficerPrincipal('demo-test', 'demo-test', 'RESOLVING_OFFICER', None, None, False))}"}
    with httpx.Client(base_url=os.getenv("NIVARAN_TEST_URL", "http://127.0.0.1:8000"), timeout=40) as http:
        def api(method, path, **kwargs):
            response = http.request(method, path, **kwargs)
            if not response.is_success:
                raise RuntimeError(f"{method} {path}: HTTP {response.status_code}")
            return response.json()

        def file(text):
            draft = api("POST", "/api/intake/session/start", json={
                "channel": "WEB", "message_id": str(uuid4()), "text": text,
            })
            route = f"/api/intake/session/{draft['draft_id']}"
            params = {"stream_token": draft["stream_token"]}
            if draft["status"] != "AWAITING_CONFIRM":
                draft = api("POST", f"{route}/reply", params=params, json={
                    "message_id": str(uuid4()), "text": "Nanded district, Nanded taluka, Mahatma Phule Market main entrance. Continue with these details.",
                })
            assert draft["status"] == "AWAITING_CONFIRM", draft["status"]
            report = api("POST", f"{route}/confirm", params=params)
            report["draft_id"] = draft["draft_id"]
            return report

        resolved = file(
            f"Synthetic QA {run_id}. A water pipeline is leaking beside Mahatma Phule Market main entrance, "
            "Nanded taluka, Nanded district. The synthetic Water Supply directory lists an outdated public helpline."
        )
        gid = resolved["grievance_id"]
        path = f"/api/grievances/{gid}"
        with psycopg.connect(dsn_from_env(), row_factory=dict_row) as db:
            for _ in range(40):
                row = db.execute(
                    "SELECT routing_reason_code, routing_lane, context_health FROM grievances WHERE grievance_id = %s",
                    (gid,),
                ).fetchone()
                db.commit()
                if row["routing_lane"]:
                    break
                time.sleep(2)
            if row["routing_reason_code"] != "HUMAN_ACTION_REQUIRED":
                raise RuntimeError(f"Synthetic case {gid} failed eligibility: {row['routing_reason_code']}")
            db.execute("INSERT INTO demo_service_directory VALUES (%s, %s)", (run_id, "000-000-0000"))
            db.execute(
                "INSERT INTO demo_resolution_authorizations (grievance_id, entry_id, approved_phone) VALUES (%s, %s, %s)",
                (gid, run_id, "000-000-0001"),
            )
            result = db.execute(
                """UPDATE grievances SET routing_lane = NULL, routing_reason_code = NULL
                   WHERE grievance_id = %s AND routing_reason_code = 'HUMAN_ACTION_REQUIRED'
                   AND solver_path IS NULL AND status = 'IN_REVIEW'""",
                (gid,),
            )
            assert result.rowcount == 1
            router._route_rows(db, [(None, {"grievance_id": gid})])
            routed = db.execute("SELECT routing_lane, routing_reason_code FROM grievances WHERE grievance_id = %s", (gid,)).fetchone()
            assert routed["routing_lane"] == "AI_LANE", routed
            db.commit()
            outcome = resolver.resolve_grievance(gid)
            assert outcome == {"lane": "AI_LANE", "verified": True}, outcome
            applied = db.execute(
                """SELECT d.public_phone = a.approved_phone AS verified, a.applied_at
                   FROM demo_resolution_authorizations a JOIN demo_service_directory d USING (entry_id)
                   WHERE a.grievance_id = %s""", (gid,),
            ).fetchone()
            assert applied["verified"] and applied["applied_at"]
            assert resolver.resolve_grievance(gid) is None
            assert api("GET", path)["status"] == "RESOLVED_PENDING_ACK"
            feedback = api("POST", f"{path}/feedback", json={
                "receipt_token": resolved["receipt_token"], "decision": "CONFIRM",
            })
            assert feedback["status"] == "CLOSED"
            print(f"AI resolver {gid}: approved synthetic action, verified read-back, safe retry, citizen confirmed", flush=True)

        if os.getenv("NIVARAN_AI_ONLY") == "1":
            from nivaran_catalog.tracing import trace_id_for

            return {
                "synthetic_run": run_id, "verified_ai": gid,
                "trace_id": trace_id_for(str(resolved["draft_id"])),
            }

        pending = file(
            f"Synthetic QA {run_id}. Garbage has accumulated next to Mahatma Phule Market main entrance in Nanded taluka."
        )
        sla_id = pending["grievance_id"]
        detail_path = f"/api/officer/grievances/{sla_id}"
        for _ in range(40):
            detail = api("GET", detail_path, headers=header)
            if detail["routing_lane"] == "HUMAN_QUEUE":
                break
            time.sleep(2)
        assert detail["routing_lane"] == "HUMAN_QUEUE"
        with psycopg.connect(dsn_from_env()) as db:
            db.execute("UPDATE grievances SET sla_due_at = NOW() + INTERVAL '20 minutes' WHERE grievance_id = %s", (sla_id,))
            assert sla.flag_at_risk(db, grievance_id=sla_id) + sla.flag_at_risk(db, grievance_id=sla_id) == 1
            db.commit()
        detail = api("GET", detail_path, headers=header)
        assert detail["sla_risk"] and not detail["sla_breached"]
        listed = api("GET", "/api/officer/cases", headers=header, params={"sla_at_risk": "true", "q": sla_id})
        assert [case["grievance_id"] for case in listed["cases"]] == [sla_id]
        print(f"SLA {sla_id}: visible before deadline, no breach, one alert after two scans", flush=True)
        return {"synthetic_run": run_id, "verified_ai": gid, "predeadline_alert": sla_id}


if __name__ == "__main__":
    print(json.dumps(run()))
