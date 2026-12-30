"""Policy transitions and agent actions through real endpoints and workers."""

import time
from datetime import timedelta
from uuid import uuid4

from .environment import ROOT

FIXTURES = ROOT / "packages/catalog/tests/fixtures/policy_updates"
CONFIG = (
    "department_directory.csv",
    "grievance_category_master.csv",
    "local_rules.csv",
    "fields.csv",
)


def start(lab, text):
    return lab.call(
        "POST",
        "/api/intake/session/start",
        json={"channel": "WEB", "message_id": str(uuid4()), "text": text},
    )


def confirm(lab, draft, answers=None):
    path = "/api/intake/session/" + draft["draft_id"]
    auth = {"Authorization": "Bearer " + draft["stream_token"]}
    if answers is not None:
        lab.call(
            "POST",
            path + "/policy-answers",
            headers=auth,
            json={"policy_answers": answers},
        )
    review = lab.call("POST", path + "/attachments/skip", headers=auth)
    assert review["status"] == "AWAITING_CONFIRM", (
        review["status"],
        review.get("questions"),
        review.get("field_errors"),
    )
    return lab.call(
        "POST",
        path + "/submit",
        headers=auth,
        json={"recovery_token": uuid4().hex + uuid4().hex},
    )


def upload(lab, version, bad=None, status=200):
    files = []
    for name in CONFIG:
        source = FIXTURES / version / name
        if bad and name == "grievance_category_master.csv":
            source = FIXTURES / "invalid_V3" / bad
        files.append(("files", (name, source.read_bytes(), "text/csv")))
    return lab.call(
        "POST",
        "/api/officer/policies/import",
        status,
        headers=lab.admin,
        data={"version": version},
        files=files,
    )


def policy_transitions(lab):
    from domain.intake_tools import IntakeToolbox
    from domain.repository import InMemoryRepository
    from nivaran_catalog import live_policy

    from services.tools.agent_policy_context import effective_catalog

    draft = start(
        lab,
        "A pothole on the public road at Municipal School main entrance in Nanded taluka is damaging cars.",
    )
    assert draft["draft_card"]["category_id"] == "C001"
    receipt = confirm(lab, draft)
    gid = receipt["grievance_id"]
    lab.enrich(gid)
    stale = start(
        lab,
        "A pothole damages vehicles outside Municipal Library main entrance in Nanded taluka.",
    )
    with lab.connect() as db:
        initial = db.execute(
            "SELECT * FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()
        original = initial["submitted_at"]
        assert initial["responsible_department_id"] == "D001" and initial[
            "sla_due_at"
        ] == original + timedelta(days=5), (
            initial["responsible_department_id"],
            initial["sla_due_at"],
            original,
        )
        history = db.execute(
            "SELECT count(*) n,md5(string_agg(row_to_json(h)::text,'' ORDER BY grievance_id)) digest FROM grievance_history h"
        ).fetchone()
        assert history["n"] == 800
    lab.check(
        "V1 real intake and filing: D001, five-day SLA; original 800 history rows present",
        grievance_id=gid,
    )
    inflight = None
    previous = None
    answers = {}
    for version, days in [("V2", 4), ("V3", 2), ("V4", 3)]:
        if version == "V3":
            for invalid in [
                "duplicate_id.csv",
                "unknown_department.csv",
                "unknown_field.csv",
                "unsafe_closure.csv",
            ]:
                rejected = upload(lab, "V3", bad=invalid, status=422)
                assert (
                    rejected.get("errors")
                    or rejected.get("issues")
                    or rejected.get("validation")
                ), rejected
                assert (
                    lab.call("GET", "/api/officer/policies/active", headers=lab.admin)[
                        "version"
                    ]
                    == "V2"
                )
                with lab.connect() as db:
                    retained = db.execute(
                        "SELECT responsible_department_id,sla_due_at FROM grievances WHERE grievance_id=%s",
                        (gid,),
                    ).fetchone()
                    assert retained["responsible_department_id"] == "D021" and retained[
                        "sla_due_at"
                    ] == original + timedelta(days=4)
                lab.check(
                    "Rejected V3 "
                    + invalid
                    + " without changing active V2 or live case"
                )
        staged = upload(lab, version)
        preview = lab.call(
            "GET", f"/api/officer/policies/{version}/preview", headers=lab.admin
        )
        assert preview
        began = time.perf_counter()
        activated = lab.call(
            "POST",
            f"/api/officer/policies/{version}/activate",
            headers=lab.admin,
            json={"checksum": staged["checksum"], "expected_active_version": previous},
        )
        elapsed = round((time.perf_counter() - began) * 1000, 2)
        assert activated["version"] == version
        with lab.connect() as db:
            row = db.execute(
                "SELECT * FROM grievances WHERE grievance_id=%s", (gid,)
            ).fetchone()
            assert row["submitted_at"] == original
            assert row["responsible_department_id"] == "D021" and row[
                "sla_due_at"
            ] == original + timedelta(days=days)
            engine = live_policy.current(db)
            assert engine.version == version
            context = effective_catalog(db, [{**row, "location": {"taluka": "Nanded"}}])
            assert (
                context[0]["department_id"] == "D021"
                and context[0]["policy_version"] == version
            )
            current_history = db.execute(
                "SELECT count(*) n,md5(string_agg(row_to_json(h)::text,'' ORDER BY grievance_id)) digest FROM grievance_history h"
            ).fetchone()
            assert history == current_history
            orders = db.execute(
                "SELECT count(*) n FROM incident_work_orders"
            ).fetchone()["n"]
        toolbox = IntakeToolbox(InMemoryRepository())
        assert (
            len(toolbox.catalog.categories) == {"V2": 40, "V3": 50, "V4": 60}[version]
        )
        resumed = lab.call(
            "GET",
            "/api/intake/session/" + stale["draft_id"],
            headers={"Authorization": "Bearer " + stale["stream_token"]},
        )
        assert resumed["policy_version"] == version
        status = lab.call(
            "POST",
            f"/api/grievances/{gid}/private-status",
            json={"receipt_token": receipt["receipt_token"]},
        )
        assert status["policy_version"] == version and status.get("field_errors")
        answers.update(
            {"landmark": "Municipal School main entrance"},
            **({"access_blocked": False} if version in ["V3", "V4"] else {}),
            **({"days_seen": 3} if version == "V4" else {}),
        )
        status = lab.call(
            "POST",
            f"/api/grievances/{gid}/policy-answers",
            json={"receipt_token": receipt["receipt_token"], "policy_answers": answers},
        )
        assert not status["field_errors"], status["field_errors"]
        lab.call(
            "POST",
            f"/api/officer/policies/{version}/activate",
            headers=lab.admin,
            json={"checksum": staged["checksum"], "expected_active_version": previous},
        )
        with lab.connect() as db:
            assert (
                db.execute("SELECT count(*) n FROM incident_work_orders").fetchone()[
                    "n"
                ]
                == orders
            )
        lab.check(
            version
            + " atomic activation, live SLA/questions, fresh agent catalog, preserved history and idempotent retry",
            activation_ms=elapsed,
            sla_days=days,
        )
        if version == "V2":
            inflight = prepare_inflight(lab)
        elif version == "V3":
            verify_inflight_superseded(lab, inflight)
        lab.portals(version)
        previous = version
    for version in ["V2", "V3"]:
        saved = lab.call("GET", "/api/officer/policies/" + version, headers=lab.admin)
        lab.call(
            "POST",
            f"/api/officer/policies/{version}/activate",
            409,
            headers=lab.admin,
            json={"checksum": saved["checksum"], "expected_active_version": "V4"},
        )
    lab.check("Backward V4→V2/V3 switching rejected; V4 remains active")


def agent_workflow(lab):
    from services.tools.department_staffing import provision
    from services.tools.policy import route

    planner = lab.worker("planner-worker")
    judge = lab.worker("judge-worker")
    draft = start(
        lab,
        "Water supply is irregular at Municipal School main entrance in Loha taluka. Please restore scheduled water supply.",
    )
    assert draft["draft_card"]["category_id"] == "C004"
    receipt = confirm(
        lab, draft, {"impact": "street", "landmark": "Municipal School main entrance"}
    )
    gid = receipt["grievance_id"]
    lab.enrich(gid)
    with lab.connect() as db:
        g = db.execute(
            "SELECT * FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()
        iid = g["incident_id"]
        dept = g["responsible_department_id"]
        parent = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (iid,)
        ).fetchone()
        assert route(db, parent)
        parent = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s", (iid,)
        ).fetchone()
        assert parent["routing_lane"] == "AI_LANE", (
            parent["routing_lane"],
            g["ext_metadata"],
        )
        issued = provision(db, dept)
        lab.staff_passwords = {
            **getattr(lab, "staff_passwords", {}),
            **{row["username"]: row["password"] for row in issued},
        }
    auth = lab.login("officer." + dept.lower())
    claim = planner.claim
    planner.claim = lambda db, event: claim(db, event, aggregate_id=str(iid))
    fixture = {
        "plan_summary": "Restore scheduled water supply",
        "confidence": 0.98,
        "reason_code": "FIELD_WORK",
        "tool_calls": [
            {
                "tool": "open_department_work_order",
                "department_id": dept,
                "instructions": "Inspect valve, restore supply and document pressure test.",
            }
        ],
        "verification_brief": {
            "expected_solution": "Supply restored and pressure tested",
            "requires_visual_proof": False,
            "department_checklists": {
                dept: [
                    {
                        "id": "repair",
                        "requirement": "Document valve inspection and pressure test",
                        "evidence_kind": "DOCUMENTED",
                    }
                ]
            },
        },
    }
    assert planner.run_once(fixture=fixture)
    assert not planner.run_once(fixture=fixture)
    with lab.connect() as db:
        orders = db.execute(
            "SELECT * FROM incident_work_orders WHERE incident_id=%s", (iid,)
        ).fetchall()
        assert len(orders) == 1 and orders[0]["department_id"] == dept
        work_id = str(orders[0]["id"])
    work = "/api/officer/work-orders/" + work_id
    from .sla_scenarios import verify_sla_delivery
    verify_sla_delivery(lab, work_id, auth)
    lab.call("POST", work + "/accept", headers=auth, json={})
    lab.call(
        "POST",
        work + "/complete",
        headers=auth,
        json={
            "completion_note": "It might be fixed, but we have no inspection record."
        },
    )
    claim = judge.claim
    judge.claim = lambda db, event: claim(db, event, aggregate_id=str(iid))
    assert judge.run_once(
        fixture={
            "verdict": "REVISION_REQUESTED",
            "confidence": 0.98,
            "matched_items": [],
            "mismatch_reason": "No inspection or test documented.",
        }
    )
    with lab.connect() as db:
        assert (
            db.execute(
                "SELECT status FROM incident_work_orders WHERE id=%s", (work_id,)
            ).fetchone()["status"]
            == "REVISION_REQUESTED"
        )
    lab.call(
        "POST",
        work + "/complete",
        headers=auth,
        json={
            "completion_note": "Inspected the valve, restored scheduled supply and pressure tested for 15 minutes without pressure loss."
        },
    )
    assert judge.run_once(
        fixture={
            "verdict": "PASS",
            "confidence": 0.98,
            "matched_items": ["repair"],
            "mismatch_reason": None,
        }
    )
    with lab.connect() as db:
        checked = db.execute(
            "SELECT status FROM incident_work_orders WHERE id=%s", (work_id,)
        ).fetchone()
        verdict = db.execute(
            "SELECT judge_verdict FROM work_order_submissions WHERE work_order_id=%s ORDER BY submission_version DESC LIMIT 1",
            (work_id,),
        ).fetchone()
        assert checked["status"] == "VERIFIED_PASS", (checked, verdict)
    # A policy-eligible AI-owned verified order can proceed directly to citizen confirmation.
    # Addressal-led approval is exercised separately by the full local workflow verifier.
    status = lab.call(
        "POST",
        f"/api/grievances/{gid}/private-status",
        json={"receipt_token": receipt["receipt_token"]},
    )
    assert status["status"] == "RESOLVED_PENDING_ACK"
    lab.call(
        "POST",
        f"/api/grievances/{gid}/feedback",
        json={"receipt_token": receipt["receipt_token"], "decision": "CONFIRM"},
    )
    status = lab.call(
        "POST",
        f"/api/grievances/{gid}/private-status",
        json={"receipt_token": receipt["receipt_token"]},
    )
    assert status["status"] == "CLOSED"
    lab.check(
        "V4 citizen→intake→real enrichment/routing→agent order→Duty→judge revision→corrected PASS→automatic confirmation request→citizen closure",
        grievance_id=gid,
    )


def informational_resolution(lab):
    """An authoritative notice answers a question; no physical repair is claimed."""
    from services.tools import notice_read
    from services.tools.policy import route

    draft = start(
        lab,
        "What are the published water supply hours at District Library main entrance in Loha taluka?",
    )
    assert draft["draft_card"]["category_id"] == "C004"
    receipt = confirm(
        lab, draft, {"impact": "single", "landmark": "District Library main entrance"}
    )
    gid = receipt["grievance_id"]
    lab.enrich(gid)
    with lab.connect() as db:
        g = db.execute(
            "SELECT * FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()
        iid = g["incident_id"]
        dept = g["responsible_department_id"]
        taluka = g["taluka_id"]
        # The model is offline: provide an explicit high-confidence classification
        # fixture. This is not a measured claim about the intake model's accuracy.
        db.execute(
            "UPDATE grievances SET intake_confidence='HIGH' WHERE grievance_id=%s",
            (gid,),
        )
        db.execute(
            """INSERT INTO department_notice_sources(source_id,issuer,allowed_hosts,department_ids,taluka_ids,enabled,allow_auto_resolution,source_kind)
           VALUES ('acceptance-approved','Synthetic approved source',ARRAY['nanded.gov.in'],%s,%s,true,true,'OFFICIAL')""",
            ([dept], [taluka]),
        )
        run = db.execute(
            "INSERT INTO notice_sync_runs(trigger,requested_by,status) VALUES ('FIXTURE','acceptance','COMPLETE') RETURNING run_id"
        ).fetchone()["run_id"]
        notice = db.execute(
            """INSERT INTO official_dept_notices(source_id,item_key,revision,run_id,content_sha256,source_url,title,notice_type,
            summary_en,citizen_next_steps,department_ids,category_ids,taluka_scope,effective_from,valid_until,auto_resolve_eligible,confidence,status,match_terms)
            VALUES ('acceptance-approved','water-hours',1,%s,%s,'https://nanded.gov.in/en/notice/acceptance-water-hours/',
            'Synthetic water schedule','SCHEDULE_ROUTINE','Synthetic approved schedule: water supply runs from 07:00 to 09:00.',
            ARRAY['Refer to the published schedule for the recorded locality.'],%s,ARRAY['C004'],%s,now()-interval '1 day',now()+interval '1 day',true,1,'ACTIVE',ARRAY['district library']) RETURNING notice_id""",
            (run, "0" * 64, [dept], [taluka]),
        ).fetchone()["notice_id"]
        incident = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (iid,)
        ).fetchone()
        assert route(db, incident)
    notice_read._CACHE.clear()
    planner = lab.worker("planner-worker")
    original = planner.claim
    planner.claim = lambda db, event: original(db, event, aggregate_id=str(iid))
    fixture = {
        "plan_summary": "Answer only the verified schedule question",
        "confidence": 0.99,
        "reason_code": "VERIFIED_INFORMATION",
        "verification_brief": None,
        "tool_calls": [
            {
                "tool": "resolve_with_official_notice",
                "notice_ids": [str(notice)],
                "resolution_text": "This model draft must not override the verified source.",
                "citizen_next_steps": ["Consult the approved notice."],
            }
        ],
    }
    assert planner.run_once(fixture=fixture)
    state = lab.call(
        "POST",
        f"/api/grievances/{gid}/private-status",
        json={"receipt_token": receipt["receipt_token"]},
    )
    with lab.connect() as db:
        disposition = db.execute(
            "SELECT routing_reason_code FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()
    assert state["status"] == "RESOLVED_PENDING_ACK", (state["status"], disposition)
    assert state["official_notices"][0]["notice_id"] == str(notice)
    assert (
        "07:00" in state["resolution_text"]
        and "model draft" not in state["resolution_text"]
    )
    with lab.connect() as db:
        assert (
            db.execute(
                "SELECT count(*) n FROM incident_work_orders WHERE incident_id=%s",
                (iid,),
            ).fetchone()["n"]
            == 0
        )
    lab.call(
        "POST",
        f"/api/grievances/{gid}/feedback",
        json={"receipt_token": receipt["receipt_token"], "decision": "CONFIRM"},
    )
    lab.check(
        "V4 informational question→approved notice→no repair order→citizen confirms; model draft cannot replace source",
        grievance_id=gid,
        confidence_scope="Explicit offline HIGH fixture, not measured model classification",
    )


def prepare_inflight(lab):
    from services.tools.policy import route

    draft = start(
        lab,
        "Water supply is irregular at Municipal School main entrance in Ardhapur taluka. Please restore water supply.",
    )
    receipt = confirm(lab, draft, {"impact": "street"})
    gid = receipt["grievance_id"]
    lab.enrich(gid)
    with lab.connect() as db:
        row = db.execute(
            "SELECT * FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()
        iid = row["incident_id"]
        dept = row["responsible_department_id"]
        parent = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (iid,)
        ).fetchone()
        assert route(db, parent)
        assert (
            db.execute(
                "SELECT routing_lane FROM incidents WHERE incident_id=%s", (iid,)
            ).fetchone()["routing_lane"]
            == "AI_LANE"
        )
    planner = lab.worker("planner-worker")
    claim = planner.claim
    planner.claim = lambda db, event: claim(db, event, aggregate_id=str(iid))
    assert planner.run_once(
        fixture={
            "plan_summary": "Restore water service",
            "confidence": 0.98,
            "reason_code": "REPAIR",
            "tool_calls": [
                {
                    "tool": "open_department_work_order",
                    "department_id": dept,
                    "instructions": "Inspect and restore supply",
                }
            ],
            "verification_brief": {
                "expected_solution": "Supply restored",
                "requires_visual_proof": False,
                "department_checklists": {
                    dept: [
                        {
                            "id": "repair",
                            "requirement": "Record inspection",
                            "evidence_kind": "DOCUMENTED",
                        }
                    ]
                },
            },
        }
    )
    with lab.connect() as db:
        work = db.execute(
            "SELECT * FROM incident_work_orders WHERE incident_id=%s", (iid,)
        ).fetchone()
    auth = lab.login("officer." + dept.lower())
    path = "/api/officer/work-orders/" + str(work["id"])
    lab.call("POST", path + "/accept", headers=auth, json={})
    lab.call(
        "POST",
        path + "/complete",
        headers=auth,
        json={
            "completion_note": "Fixture inspection and restoration recorded under V2."
        },
    )
    lab.check(
        "V2 real agent order submitted for verification immediately before policy shift",
        grievance_id=gid,
    )
    return {
        "gid": gid,
        "iid": iid,
        "work_id": work["id"],
        "auth": auth,
        "receipt": receipt,
    }


def verify_inflight_superseded(lab, case):
    judge = lab.worker("judge-worker")
    claim = judge.claim
    judge.claim = lambda db, event: claim(db, event, aggregate_id=str(case["iid"]))
    assert judge.run_once(
        fixture={
            "verdict": "PASS",
            "confidence": 0.99,
            "matched_items": ["repair"],
            "mismatch_reason": None,
        }
    )
    with lab.connect() as db:
        work = db.execute(
            "SELECT status FROM incident_work_orders WHERE id=%s", (case["work_id"],)
        ).fetchone()
        current = db.execute(
            "SELECT status,routing_lane FROM grievances WHERE grievance_id=%s",
            (case["gid"],),
        ).fetchone()
        assert work["status"] == "RETURNED"
        assert current["routing_lane"] == "HUMAN_QUEUE" and current["status"] not in (
            "CLOSED",
            "RESOLVED",
            "RESOLVED_PENDING_ACK",
        )
    lab.call(
        "POST",
        "/api/officer/work-orders/" + str(case["work_id"]) + "/complete",
        403,
        headers=case["auth"],
        json={"completion_note": "Retry old V2 completion after V3 activation"},
    )
    status = lab.call(
        "POST",
        "/api/grievances/" + case["gid"] + "/private-status",
        json={"receipt_token": case["receipt"]["receipt_token"]},
    )
    assert any(item["field_id"] == "affected_sites" for item in status["field_errors"])
    lab.check(
        "V3 rejects stale V2 judge result and old department task; preserves work history and asks new required question"
    )


def addressal_escalation(lab):
    """Real staff APIs and injected clock, then evidence and citizen confirmation."""
    from services.tools import escalation, escalation_notifications
    from services.tools.department_staffing import provision
    from services.tools.incident_actions import handoff

    draft = start(
        lab,
        "Water supply is irregular at Municipal School main entrance in Nanded taluka. Restore the scheduled supply.",
    )
    receipt = confirm(
        lab, draft, {"impact": "street", "landmark": "Municipal School main entrance"}
    )
    gid = receipt["grievance_id"]
    lab.enrich(gid)
    with lab.connect() as db:
        case = db.execute(
            "SELECT * FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()
        iid = case["incident_id"]
        dept = case["responsible_department_id"]
        parent = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (iid,)
        ).fetchone()
        handoff(db, iid, "ACCEPTANCE_ADDRESSAL_REVIEW")
        accounts = provision(db, dept)
        original = db.execute(
            "SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s",
            (gid,),
        ).fetchone()
        staff_rows = db.execute(
            "SELECT username,department_level FROM officer_accounts WHERE department_id=%s AND role='OFFICER'",
            (dept,),
        ).fetchall()
    passwords = {r["username"]: r["password"] for r in accounts}
    # V4 portal verification may already have provisioned D002's two upper levels.
    # Preserve their credentials in the fixture lab instead of resetting passwords.
    passwords.update(getattr(lab, "staff_passwords", {}))
    staff = {
        r["department_level"]: lab.login(
            r["username"], passwords.get(r["username"], lab.password)
        )
        for r in staff_rows
    }
    base = "/api/officer/incidents/" + parent["incident_code"]
    work = lab.call(
        "POST",
        base + "/dispatch",
        headers=lab.central,
        json={
            "department_id": dept,
            "instructions": "Inspect supply valve and document restoration and pressure testing.",
        },
    )["orders"][0]
    path = "/api/officer/work-orders/" + str(work["id"])
    lab.call("POST", path + "/accept", headers=staff["DUTY"], json={})
    for level, next_level in [
        ("DUTY", "SUPERVISOR"),
        ("SUPERVISOR", "SENIOR"),
        ("SENIOR", "SENIOR"),
    ]:
        with lab.connect() as db:
            state = escalation.snapshot(db, gid)
            due = state["level_due_at"]
            assert state["level"] == level
            assert (
                escalation.scan(
                    db, now=due - timedelta(microseconds=1), grievance_id=gid
                )
                == 0
            )
            assert escalation.scan(db, now=due, grievance_id=gid) == 1
            assert escalation.scan(db, now=due, grievance_id=gid) == 0
            escalation_notifications.dispatch(db)
            final = escalation.snapshot(db, gid)
            assert final["level"] == next_level
            assert (
                original
                == db.execute(
                    "SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s",
                    (gid,),
                ).fetchone()
            )
        notices = lab.call(
            "GET",
            "/api/officer/escalations/notifications",
            headers=lab.central if level == "SENIOR" else staff[next_level],
        )["notifications"]
        assert any(
            n["grievance_id"] == gid
            and n["kind"]
            == ("INTERVENTION_REQUIRED" if level == "SENIOR" else "ADVANCED")
            for n in notices
        )
        if level != "SENIOR":
            lab.call(
                "POST",
                path + "/interim-relief",
                headers=staff[next_level],
                json={
                    "interim_relief_note": next_level
                    + " arranged alternate supply while repair proceeds"
                },
            )
    assert final["intervention_required"]
    lab.call(
        "POST",
        path + "/complete",
        headers=staff["SENIOR"],
        json={
            "completion_note": "Inspected and opened the valve, restored supply and verified pressure for 15 minutes without loss."
        },
    )
    judge = lab.worker("judge-worker")
    claim = judge.claim
    judge.claim = lambda db, event: claim(db, event, aggregate_id=str(iid))
    assert judge.run_once(
        fixture={
            "verdict": "PASS",
            "confidence": 0.99,
            "matched_items": ["assigned-work"],
            "mismatch_reason": None,
        }
    )
    lab.call(
        "POST",
        base + "/approve-resolve",
        headers=lab.central,
        json={
            "completion_note": "Addressal reviewed the documented inspection and pressure test after intervention."
        },
    )
    private = {"receipt_token": receipt["receipt_token"]}
    assert (
        lab.call("POST", f"/api/grievances/{gid}/private-status", json=private)[
            "status"
        ]
        == "RESOLVED_PENDING_ACK"
    )
    lab.call(
        "POST",
        f"/api/grievances/{gid}/feedback",
        json={**private, "decision": "CONFIRM"},
    )
    assert (
        lab.call("POST", f"/api/grievances/{gid}/private-status", json=private)[
            "status"
        ]
        == "CLOSED"
    )
    with lab.connect() as db:
        assert (
            db.execute(
                "SELECT count(*) n FROM incident_work_orders WHERE incident_id=%s",
                (iid,),
            ).fetchone()["n"]
            == 1
        )
    lab.check(
        "Addressal→Duty→missed deadlines→Supervisor→Senior→Addressal intervention→judge→Addressal approval→citizen closure",
        grievance_id=gid,
    )


def visual_confirmation_workflow(lab):
    """Even a model's visual PASS cannot silently bypass Addressal verification."""
    from services.tools.department_staffing import provision
    from services.tools.incident_actions import handoff

    draft = start(
        lab,
        "A large pothole on the public road at Municipal School main entrance in Loha taluka is damaging vehicles.",
    )
    path = "/api/intake/session/" + draft["draft_id"]
    auth = {"Authorization": "Bearer " + draft["stream_token"]}
    before = (ROOT / "apps/web/public/images/impact-road.jpg").read_bytes()
    lab.call(
        "POST",
        path + "/attachments",
        headers=auth,
        files={"file": ("before.jpg", before, "image/jpeg")},
    )
    receipt = confirm(
        lab,
        draft,
        {
            "landmark": "Municipal School main entrance",
            "access_blocked": False,
            "days_seen": 3,
        },
    )
    gid = receipt["grievance_id"]
    lab.enrich(gid)
    with lab.connect() as db:
        case = db.execute(
            "SELECT * FROM grievances WHERE grievance_id=%s", (gid,)
        ).fetchone()
        iid = case["incident_id"]
        dept = case["responsible_department_id"]
        parent = db.execute(
            "SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (iid,)
        ).fetchone()
        handoff(db, iid, "ACCEPTANCE_PHOTO_REVIEW")
        issued = provision(db, dept)
    passwords = {r["username"]: r["password"] for r in issued}
    officer = "officer." + dept.lower()
    staff = lab.login(officer, passwords.get(officer, lab.password))
    order = lab.call(
        "POST",
        "/api/officer/incidents/" + parent["incident_code"] + "/dispatch",
        headers=lab.central,
        json={
            "department_id": dept,
            "instructions": "Repair road and provide paired visual evidence.",
        },
    )["orders"][0]
    work = "/api/officer/work-orders/" + str(order["id"])
    lab.call("POST", work + "/accept", headers=staff, json={})
    after = (ROOT / "apps/web/public/images/impact-water.jpg").read_bytes()
    lab.call(
        "POST",
        work + "/atr-proof",
        headers=staff,
        files={"file": ("different-scene.jpg", after, "image/jpeg")},
    )
    lab.call(
        "POST",
        work + "/complete",
        headers=staff,
        json={
            "completion_note": "Synthetic claim of completed repair; Addressal must check the evidence."
        },
    )
    judge = lab.worker("judge-worker")
    claim = judge.claim
    judge.claim = lambda db, event: claim(db, event, aggregate_id=str(iid))
    assert judge.run_once(
        fixture={
            "verdict": "PASS",
            "confidence": 0.99,
            "matched_items": ["assigned-work"],
            "mismatch_reason": None,
            "location_match": "SUPPORTED",
        }
    )
    with lab.connect() as db:
        result = db.execute(
            "SELECT status FROM incident_work_orders WHERE id=%s", (order["id"],)
        ).fetchone()
        assert result["status"] == "WORK_COMPLETED"
        incident = db.execute(
            "SELECT status,routing_lane FROM incidents WHERE incident_id=%s", (iid,)
        ).fetchone()
        assert (
            incident["status"] == "READY_FOR_CENTRAL_APPROVAL"
            and incident["routing_lane"] == "HUMAN_QUEUE"
        )
    private = lab.call(
        "POST",
        f"/api/grievances/{gid}/private-status",
        json={"receipt_token": receipt["receipt_token"]},
    )
    assert private["status"] not in ("RESOLVED_PENDING_ACK", "RESOLVED", "CLOSED")
    lab.check(
        "Visual model PASS stays advisory: actual work submission waits for Addressal confirmation and cannot auto-close",
        grievance_id=gid,
    )
    approval = "/api/officer/incidents/" + parent["incident_code"] + "/approve-resolve"
    lab.call(
        "POST",
        approval,
        403,
        headers=staff,
        json={
            "completion_note": "Department account must not approve its own visual resolution."
        },
    )
    # Explicit synthetic HUMAN approval fixture tests permissions and transitions,
    # not the authenticity of the deliberately mismatched demo images.
    note = "Synthetic human approval fixture: Addressal recorded independent field verification for this test."
    if lab.browser:
        import json
        import subprocess

        payload = {
            "api": lab.url,
            "admin": lab.frontend_urls["admin"],
            "password": lab.password,
            "code": parent["incident_code"],
            "note": note,
        }
        subprocess.run(
            ["node", str(ROOT / "scripts/workflow_checks/approve_visual.mjs")],
            input=json.dumps(payload),
            text=True,
            check=True,
            cwd=ROOT,
            env=lab.env,
        )
    else:
        lab.call("POST", approval, headers=lab.central, json={"completion_note": note})
    private = {"receipt_token": receipt["receipt_token"]}
    assert (
        lab.call("POST", f"/api/grievances/{gid}/private-status", json=private)[
            "status"
        ]
        == "RESOLVED_PENDING_ACK"
    )
    lab.call(
        "POST",
        f"/api/grievances/{gid}/feedback",
        json={**private, "decision": "CONFIRM"},
    )
    assert (
        lab.call("POST", f"/api/grievances/{gid}/private-status", json=private)[
            "status"
        ]
        == "CLOSED"
    )
    lab.check(
        "Judge visual recommendation→Addressal-only approval→citizen confirmation; department self-approval denied",
        grievance_id=gid,
    )
