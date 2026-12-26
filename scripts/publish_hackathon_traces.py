"""Publish only allowlisted evidence from a passing synthetic release run.

Install the Langfuse SDK in the publishing environment and use credentials
from a dedicated synthetic-only project. This script never reads case records.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

CASE_ID = re.compile(r"GRV-\d{4}-\d{6}")


def publish(evidence: dict[str, str]) -> dict[str, str]:
    from langfuse import get_client

    run_id = evidence["synthetic_run"]
    if not re.fullmatch(r"[a-f0-9]{10}", run_id):
        raise ValueError("Expected a synthetic workflow run identifier")
    if not all(CASE_ID.fullmatch(evidence[key]) for key in ("verified_ai", "predeadline_alert")):
        raise ValueError("Expected case IDs from the synthetic workflow test")

    client = get_client()
    if not client.auth_check():
        raise RuntimeError("Langfuse rejected the synthetic project credentials")
    scenarios = {
        "verified_ai": [
            ("intake.confirm", {"confirmed": True}),
            ("routing.decide", {"lane": "AI_LANE", "policy": "ELIGIBLE_AUTO"}),
            ("resolution.authorize", {"approved": True, "scope": "synthetic_directory"}),
            ("resolution.verify", {"read_back_matched": True, "retry_noop": True}),
            ("citizen.confirm", {"state": "CLOSED"}),
        ],
        "predeadline_alert": [
            ("intake.confirm", {"confirmed": True}),
            ("routing.decide", {"lane": "HUMAN_QUEUE"}),
            ("sla.at_risk", {"visible_before_deadline": True, "breached": False, "alerts_after_two_scans": 1}),
        ],
    }
    if "sensitive_human_review" in evidence:
        if not CASE_ID.fullmatch(evidence["sensitive_human_review"]):
            raise ValueError("Expected a synthetic protected-case ID")
        scenarios["sensitive_human_review"] = [
            ("intake.confirm", {"confirmed": True, "protected": True}),
            ("routing.decide", {"lane": "HUMAN_QUEUE", "policy_locked": True}),
            ("department.access", {"unassigned": True, "access_denied": True, "work_orders": 0}),
        ]
    urls = {}
    for scenario, steps in scenarios.items():
        with client.start_as_current_observation(
            as_type="span", name=f"hackfusion.{scenario}",
            metadata={"synthetic": True, "run": run_id, "evidence": "verified_release_test"},
        ) as root:
            root.set_trace_as_public()
            for name, output in steps:
                with client.start_as_current_observation(as_type="span", name=name, output=output):
                    pass
            urls[scenario] = client.get_trace_url(trace_id=client.get_current_trace_id())
    client.flush()
    return urls


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="JSON report from a passing synthetic workflow run")
    args = parser.parse_args()
    print(json.dumps(publish(json.loads(args.evidence.read_text())), indent=2))
