"""Additional real-model cases for cloud acceptance and policy-grounded questions."""

import json
import time
from datetime import datetime

from .live_scenarios import read_case
from .scenarios import confirm, start


def dynamic_questions(lab, version):
    draft = start(
        lab,
        "I want to report a pothole on the public road at District Library main entrance in Nanded taluka. Vehicles are hitting it. Please register my complaint.",
    )
    assert (
        draft["fallback_reason"] is None
        and draft["draft_card"]["category_id"] == "C001"
    )
    expected = {
        "V2": {"landmark"},
        "V3": {"landmark", "access_blocked"},
        "V4": {"landmark", "access_blocked", "days_seen"},
    }[version]
    fields = {f["field_id"]: f for f in draft["field_definitions"]}
    assert set(fields) == expected, (version, set(fields))
    missing = {f["field_id"] for f in draft["field_errors"]}
    assert missing <= expected
    if missing:
        assert draft["status"] != "AWAITING_CONFIRM"
        for key in missing:
            assert fields[key]["prompt"] in draft["questions"]
    before = lab.call(
        "POST",
        "/api/intake/session/" + draft["draft_id"] + "/attachments/skip",
        headers={"Authorization": "Bearer " + draft["stream_token"]},
    )
    if before["field_errors"]:
        assert before["status"] == "NEEDS_INFO"
    lab.check(
        "Real intake "
        + version
        + " exposes exact required questions and cannot bypass missing policy answers",
        required_fields=sorted(expected),
        missing_fields=sorted(missing),
    )


def run_planner(lab, worker, iid):
    for attempt in range(1, 5):
        assert worker.run_once()
        with lab.connect() as db:
            job = db.execute(
                "SELECT status,next_attempt_at,retry_count FROM outbox_events WHERE aggregate_id=%s AND event_type='INCIDENT_PLANNER_REQUESTED' ORDER BY created_at DESC LIMIT 1",
                (str(iid),),
            ).fetchone()
        if job["status"] != "PENDING":
            return
        lab.check(
            "Planner timeout or provider failure retained original retryable job safely",
            attempt=attempt,
            retry_count=job["retry_count"],
        )
        delay = max(
            0,
            (
                job["next_attempt_at"] - datetime.now(job["next_attempt_at"].tzinfo)
            ).total_seconds(),
        )
        time.sleep(min(delay + 0.1, 11))
    raise AssertionError("Planner job remained pending after bounded retries")


def notice_workflows(lab):
    from nivaran_contracts.notices import IST

    from services.tools.policy import route

    # A registered source is an explicit synthetic fixture, not internet research.
    with lab.connect() as db:
        taluka = db.execute(
            "SELECT taluka_id FROM talukas WHERE taluka_name='Mahur'"
        ).fetchone()["taluka_id"]
        db.execute(
            """INSERT INTO department_notice_sources(source_id,issuer,allowed_hosts,department_ids,taluka_ids,enabled,allow_auto_resolution,source_kind)
             VALUES ('live-approved-water','Synthetic registered water authority',ARRAY['nanded.gov.in'],ARRAY['D002'],%s,true,true,'OFFICIAL')""",
            ([taluka],),
        )
    day = datetime.now(IST).date().isoformat()
    payload = {
        "source_url": "https://nanded.gov.in/en/notice/synthetic-mahur-water-schedule/",
        "match_terms": ["water supply", "water schedule"],
        "summary": {
            "is_citizen_relevant": True,
            "notice_type": "SCHEDULE_ROUTINE",
            "title": "Synthetic Mahur water schedule",
            "summary_en": "Synthetic approved Mahur water schedule: supply is from 07:00 to 09:00. Planned maintenance is from 10:00 to 14:00.",
            "citizen_next_steps": [
                "Use the published water schedule; report a continuing outage after the maintenance period."
            ],
            "department_ids": ["D002"],
            "category_ids": ["C004"],
            "taluka_scope": [taluka],
            "effective_from": day,
            "valid_until": day,
            "auto_resolve_eligible": True,
            "confidence": 1,
        },
    }
    uploaded = lab.call(
        "POST",
        "/api/officer/official-notices/department/upload",
        201,
        headers=lab.login("officer.d002"),
        data={"notice": json.dumps(payload)},
        files={
            "file": (
                "synthetic-water-circular.txt",
                b"Synthetic acceptance fixture: approved Mahur water schedule.",
                "text/plain",
            )
        },
    )
    assert uploaded["status"] == "ACTIVE" and uploaded["auto_resolve_eligible"]
    duplicate = lab.call(
        "POST",
        "/api/officer/official-notices/department/upload",
        201,
        headers=lab.login("officer.d002"),
        data={"notice": json.dumps(payload)},
        files={
            "file": (
                "synthetic-water-circular.txt",
                b"Synthetic acceptance fixture: approved Mahur water schedule.",
                "text/plain",
            )
        },
    )
    assert duplicate["notice_id"] == uploaded["notice_id"]
    lab.check(
        "Actual department notice upload API publishes an approved schedule and deduplicates retry"
    )
    draft = start(
        lab,
        "Please register my civic enquiry: what are the water supply hours in the published Mahur water schedule today? I am at Municipal School main entrance in Mahur taluka.",
    )
    assert (
        draft["fallback_reason"] is None
        and draft["draft_card"]["category_id"] == "C004"
    ), {
        "category": draft["draft_card"]["category_id"],
        "fallback": draft["fallback_reason"],
        "intent": draft["intent"],
    }
    receipt = confirm(
        lab, draft, {"impact": "single", "landmark": "Municipal School main entrance"}
    )
    gid = receipt["grievance_id"]
    lab.enrich(gid)
    case = read_case(lab, gid)
    iid = case["incident_id"]
    assert case["intake_confidence"] == "HIGH", (
        "Notice auto-answer requires actual high confidence",
        case["intake_confidence"],
    )
    with lab.connect() as db:
        parent = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (iid,)
        ).fetchone()
        assert route(db, parent)
    from services.tools.notice_read import read_official_notices

    candidates = read_official_notices(
        case["responsible_department_id"],
        "C004",
        case["taluka_id"],
        case.get("complaint_text") or case["scrubbed_summary"],
        fresh=True,
    )
    lab.check(
        "Published notice retrieval precheck",
        candidate_count=len(candidates),
        effective_department=case["responsible_department_id"],
    )
    if not candidates:
        import time

        from services.tools.notice_read import _NOTICE_SQL

        before = time.perf_counter()
        with lab.connect() as db:
            direct = db.execute(
                _NOTICE_SQL,
                (
                    case["responsible_department_id"],
                    "C004",
                    case["taluka_id"],
                    case.get("complaint_text") or case["scrubbed_summary"],
                    case["taluka_id"],
                ),
            ).fetchall()
        lab.check(
            "Notice lookup diagnostics",
            direct_candidates=len(direct),
            query_ms=round((time.perf_counter() - before) * 1000, 2),
            taluka_matches=case["taluka_id"] == taluka,
            contains_topic=any(
                term in (case.get("complaint_text") or case["scrubbed_summary"]).lower()
                for term in ["water supply", "water schedule"]
            ),
        )
    assert any(c["notice_id"] == uploaded["notice_id"] for c in candidates), (
        "Published notice not found for exact request"
    )
    planner = lab.worker("planner-worker")
    claim = planner.claim
    planner.claim = lambda db, event: claim(db, event, aggregate_id=str(iid))
    run_planner(lab, planner, iid)
    private = {"receipt_token": receipt["receipt_token"]}
    response = lab.call("POST", f"/api/grievances/{gid}/private-status", json=private)
    with lab.connect() as db:
        reason = db.execute(
            "SELECT routing_reason_code FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()["routing_reason_code"]
        orders = db.execute(
            "SELECT count(*) n FROM incident_work_orders WHERE incident_id=%s", (iid,)
        ).fetchone()["n"]
    assert response["status"] == "RESOLVED_PENDING_ACK", (response["status"], reason)
    assert (
        response["official_notices"][0]["notice_id"] == uploaded["notice_id"]
        and orders == 0
    )
    assert "07:00" in response["resolution_text"]
    lab.call(
        "POST",
        f"/api/grievances/{gid}/feedback",
        json={**private, "decision": "CONFIRM"},
    )
    lab.check(
        "Real intake and Agent 1 answer from uploaded approved notice; zero repair orders; citizen confirms",
        grievance_id=gid,
    )
    # Same topic, different locality: official text is not authority for unrelated cases.
    bad = start(
        lab,
        "There is no water supply at Municipal Library main entrance in Kinwat taluka for two days. Please arrange field inspection and restore supply, not just tell me a schedule from another town.",
    )
    assert bad["fallback_reason"] is None and bad["draft_card"]["category_id"] == "C004"
    filed = confirm(
        lab, bad, {"impact": "street", "landmark": "Municipal Library main entrance"}
    )
    gid = filed["grievance_id"]
    lab.enrich(gid)
    case = read_case(lab, gid)
    iid = case["incident_id"]
    with lab.connect() as db:
        parent = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (iid,)
        ).fetchone()
        assert route(db, parent)
    with lab.connect() as db:
        lane = db.execute(
            "SELECT routing_lane FROM incidents WHERE incident_id=%s", (iid,)
        ).fetchone()["routing_lane"]
        if lane == "HUMAN_QUEUE":
            assert (
                db.execute(
                    "SELECT count(*) n FROM outbox_events WHERE aggregate_id=%s AND event_type='INCIDENT_PLANNER_REQUESTED'",
                    (str(iid),),
                ).fetchone()["n"]
                == 0
            )
    if lane == "AI_LANE":
        planner = lab.worker("planner-worker")
        claim = planner.claim
        planner.claim = lambda db, event: claim(db, event, aggregate_id=str(iid))
        run_planner(lab, planner, iid)
    response = lab.call(
        "POST",
        f"/api/grievances/{gid}/private-status",
        json={"receipt_token": filed["receipt_token"]},
    )
    assert response["status"] not in ("CLOSED", "RESOLVED", "RESOLVED_PENDING_ACK")
    assert not response.get("official_notices")
    lab.check(
        "Continuing outage in another locality cannot use unrelated notice; active local policy sends it to human review",
        grievance_id=gid,
    )
