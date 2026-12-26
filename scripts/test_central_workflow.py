"""Smoke test the deployed workflow using synthetic grievances in the configured environment."""

from __future__ import annotations

import os
import time
from uuid import uuid4

import httpx


def run(base_url: str, resolver_token: str, department_tokens: dict[str, str]) -> None:
    with httpx.Client(base_url=base_url, timeout=40) as client:
        def call(method, path, expected=200, token=None, **kwargs):
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            response = client.request(method, path, headers=headers, **kwargs)
            if response.status_code != expected:
                raise AssertionError(f"{method} {path}: expected {expected}, got {response.status_code}")
            return response.json()

        def file_report(text, follow_up):
            draft = call("POST", "/api/intake/session/start", json={
                "channel": "WEB", "message_id": str(uuid4()), "text": text,
            })
            draft_id, stream = draft["draft_id"], draft["stream_token"]
            route = f"/api/intake/session/{draft_id}"
            if draft["status"] != "AWAITING_CONFIRM":
                draft = call("POST", f"{route}/reply", params={"stream_token": stream}, json={
                    "message_id": str(uuid4()), "text": follow_up,
                })
            if draft["status"] != "AWAITING_CONFIRM":
                raise AssertionError(f"Synthetic intake expected confirmation, got {draft['status']}")
            return call("POST", f"{route}/confirm", params={"stream_token": stream})

        def wait_for_human(grievance_id):
            case_path = f"/api/officer/grievances/{grievance_id}"
            for _ in range(50):
                detail = call("GET", case_path, token=resolver_token)
                if detail["routing_lane"] == "HUMAN_QUEUE":
                    assert detail["department_assignment_pending"]
                    return detail
                time.sleep(2)
            raise AssertionError(f"Case {grievance_id} did not enter the human queue")

        location = "Shivaji Chowk main market near Nanded Central Bus Stand, Nanded taluka, Nanded district."
        examples = [
            ("water", f"Synthetic QA exercise. A municipal water pipeline is leaking at {location}"),
            ("waste", f"Synthetic QA exercise. Garbage has accumulated at {location}"),
        ]
        for label, text in examples:
            report = file_report(text, f"{location} No photo.")
            grievance_id = report["grievance_id"]
            detail = wait_for_human(grievance_id)
            department = detail["suggested_department_id"]
            department_token = department_tokens[department]
            case_path = f"/api/officer/grievances/{grievance_id}"
            call("GET", case_path, expected=403, token=department_token)
            assert call("GET", f"{case_path}/tasks", token=resolver_token)["tasks"] == []
            call("POST", f"{case_path}/dispatch", expected=403, token=department_token, json={})
            task = call("POST", f"{case_path}/dispatch", token=resolver_token, json={
                "department_id": department, "notes": "Synthetic integration verification.",
            })
            call("POST", f"{case_path}/dispatch", expected=409, token=resolver_token, json={})
            assigned = call("GET", case_path, token=department_token)
            assert assigned["status"] == "WAITING_ON_DEPT" and not assigned["department_assignment_pending"]
            call("POST", f"/api/officer/tasks/{task['task_id']}/status", token=department_token, json={"status": "done"})
            public_path = f"/api/grievances/{grievance_id}"
            assert call("GET", public_path)["status"] == "RESOLVED_PENDING_ACK"
            decision = "CONFIRM" if label == "water" else "DISPUTE"
            feedback = call("POST", f"{public_path}/feedback", json={
                "receipt_token": report["receipt_token"], "decision": decision,
            })
            assert feedback["status"] == ("CLOSED" if decision == "CONFIRM" else "DISPUTED")
            print(f"{label}: {grievance_id} access, assignment, duplicate dispatch, completion and {decision.lower()} passed")


if __name__ == "__main__":
    import json

    run(os.environ["NIVARAN_TEST_URL"], os.environ["NIVARAN_TEST_RESOLVER_TOKEN"],
        json.loads(os.environ["NIVARAN_TEST_DEPARTMENT_TOKENS"]))
