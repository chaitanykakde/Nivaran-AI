"""Opt-in local HTTP/PostgreSQL smoke tests for the incident desks.

Run only against the disposable fixture database and loopback API configured by
the local desk runbook. The tests create synthetic grievances and work orders.
"""
from __future__ import annotations

import struct
import zlib
import importlib.util
import os
from pathlib import Path
import sys
import uuid
from urllib.parse import urlsplit

import httpx
import pytest

URL = os.getenv("NIVARAN_DESK_TEST_URL")
DSN = os.getenv("NIVARAN_DESK_TEST_DSN")
pytestmark = pytest.mark.skipif(not URL or not DSN, reason="isolated local incident desk API and DB required")
def fixture_photo(color=(208, 220, 225)):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0)
    pixels = (b"\x00" + bytes(color) * 64) * 64
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


PHOTO = fixture_photo()
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def lab(monkeypatch):
    import psycopg
    from psycopg.rows import dict_row
    from guards.officer_auth import OfficerPrincipal, issue_token

    assert urlsplit(URL).hostname in ("localhost", "127.0.0.1")
    assert urlsplit(DSN).hostname in ("localhost", "127.0.0.1")
    assert urlsplit(DSN).path in ("/nivaran_desk", "/nivaran_proof_test")
    with httpx.Client(base_url=URL, timeout=10) as api, psycopg.connect(DSN, row_factory=dict_row) as db:
        def login(username):
            result = api.post("/api/officer/login", json={"username":username,"password":"nivaran_officer_dev_only"})
            assert result.status_code == 200, result.text
            return result.json()["token"]

        roles = {key:login(user) for key,user in {
            "central":"resolver","water":"officer.d002","roads":"officer.d001","other":"officer.d003",
        }.items()}
        with monkeypatch.context() as fixture_env:
            fixture_env.setenv("OFFICER_JWT_SECRET", os.environ["NIVARAN_DESK_TEST_SIGNING_KEY"])
            roles["wrong_taluka"] = issue_token(OfficerPrincipal("desk-scope","desk-scope","OFFICER","D002","not-the-task-taluka",False))
            roles["protected_central"] = issue_token(OfficerPrincipal("desk-protected","desk-protected","RESOLVING_OFFICER",None,None,True))

        def request(method, path, role=None, code=200, **kwargs):
            headers={"Authorization":f"Bearer {roles[role]}"} if role else {}
            response=api.request(method,path,headers=headers,**kwargs)
            assert response.status_code == code, (method,path,response.status_code,response.text)
            return response

        def member(*, parent=None, sensitive=False, lane="HUMAN_QUEUE", taluka=None, gid=None):
            from nivaran_contracts import hash_token
            from psycopg.types.json import Jsonb

            gid=gid or f"GRV-2026-{uuid.uuid4().int % 900000+100000}"
            receipt=uuid.uuid4().hex+uuid.uuid4().hex
            taluka=taluka or db.execute("SELECT taluka_id FROM talukas ORDER BY taluka_id LIMIT 1").fetchone()["taluka_id"]
            link=db.execute(
                """INSERT INTO grievances (grievance_id,incident_id,category_id,responsible_department_id,taluka_id,
                    scrubbed_summary,complaint_text,status,routing_lane,ext_metadata,sensitive,identity_hiding,
                    privacy_mode,anon_relay_token,sla_due_at,context_health)
                   VALUES (%s,%s,%s,%s,%s,'Synthetic water service evidence','Synthetic water service evidence',
                    'IN_REVIEW',%s,%s,%s,%s,%s,%s,now()+interval '8 hours','OK') RETURNING incident_id""",
                (gid,parent,"C017" if sensitive else "C003","D017" if sensitive else "D002",taluka,lane,
                 Jsonb({"department_assignment_pending":True}),sensitive,sensitive,
                 "MASKED_RELAY" if sensitive else "ANONYMOUS","ANON-LOCALTEST" if sensitive else None),
            ).fetchone()["incident_id"]
            i=db.execute(
                """UPDATE incidents SET member_count=(SELECT count(*) FROM grievances WHERE incident_id=%s)
                   WHERE incident_id=%s RETURNING incident_code""",(link,link),
            ).fetchone()["incident_code"]
            db.execute("INSERT INTO receipt_tokens(grievance_id,token_hash,expires_at) VALUES (%s,%s,now()+interval '1 day')",(gid,hash_token(receipt)))
            db.commit()
            return {"id":link,"code":i,"gid":gid,"receipt":receipt}

        yield api, db, request, member


def test_joint_scope_approval_repeat_disputes_and_blind_thread(lab):
    import psycopg

    _,db,req,member=lab
    first=member()
    second=member(parent=first["id"])
    base=f"/api/officer/incidents/{first['code']}"
    req("POST",base+"/joint-work-order","water",403,json={"departments":["D001","D002"],"instructions":"Verify field condition."})
    tasks=req("POST",base+"/joint-work-order","central",json={"departments":["D001","D002"],"instructions":"Verify field condition."}).json()["orders"]
    ids={t["department_id"]:t["id"] for t in tasks}
    water=f"/api/officer/work-orders/{ids['D002']}"
    roads=f"/api/officer/work-orders/{ids['D001']}"
    req("POST",base+"/sla-reminder","central")
    assert any(w["id"]==ids["D002"] and w["sla_reminded_at"] for w in req(
        "GET","/api/officer/department/work-orders","water",
    ).json()["orders"])
    req("GET",water,"other",403)
    req("GET",water,"wrong_taluka",403)
    req("GET",base,"water",403)
    req("POST",roads+"/accept","water",403,json={})
    req("POST",base+"/approve-resolve","central",409,json={"completion_note":"Both teams finished."})
    with pytest.raises(psycopg.errors.CheckViolation):
        with db.transaction():
            db.execute("UPDATE incidents SET status='RESOLVED' WHERE incident_id=%s",(first["id"],))
    db.rollback()
    req("POST",water+"/accept","water",json={"assigned_crew_note":"Local fixture crew"})
    req("POST",water+"/interim-relief","water",json={"interim_relief_note":"Temporary supply provided"})
    uploaded=req("POST",water+"/atr-proof","water",files={"file":("proof.png",PHOTO,"image/png")}).json()
    req("GET",uploaded["preview_url"],"water")
    req("GET",uploaded["preview_url"],"roads",403)
    req("GET",uploaded["preview_url"],"wrong_taluka",403)
    req("POST",water+"/complete","water",json={"completion_note":"Inspection reported complete"})
    req("POST",base+"/approve-resolve","central",409,json={"completion_note":"One team remains."})
    req("POST",roads+"/waive","central",json={"reason":"No road damage on local inspection"})
    resolved=req("POST",base+"/approve-resolve","central",json={"completion_note":"Fixture work and review completed."}).json()
    assert set(resolved["grievance_ids"])=={first["gid"],second["gid"]}
    for fixture, decision, note in ((first,"CONFIRM","Confirmed"),(second,"DISPUTE","The leak returned.")):
        req("POST",f"/api/grievances/{fixture['gid']}/feedback",
            json={"decision":decision,"receipt_token":fixture["receipt"],"note":note})
    split=db.execute("""SELECT g.incident_id,g.dispute_reason,g.disputed_at,i.incident_code,i.parent_incident_id
                        FROM grievances g JOIN incidents i USING(incident_id) WHERE grievance_id=%s""",(second["gid"],)).fetchone()
    assert split["parent_incident_id"]==first["id"] and split["disputed_at"] and split["dispute_reason"]=="The leak returned."
    assert db.execute("SELECT status FROM grievances WHERE grievance_id=%s",(first["gid"],)).fetchone()["status"]=="CLOSED"
    db.commit()
    branch=f"/api/officer/incidents/{split['incident_code']}"
    new=req("POST",branch+"/dispatch","central",json={"department_id":"D002","instructions":"Re-inspect the site."}).json()["orders"][0]["id"]
    task=f"/api/officer/work-orders/{new}"
    req("POST",branch+"/messages","water",json={"grievance_id":second["gid"],"body":"Which side of the road?","work_order_id":new})
    req("POST",f"/api/grievances/{second['gid']}/messages",json={"body":"The market side.","receipt_token":second["receipt"]})
    assert len(req("GET",branch+f"/messages?work_order_id={new}","water").json()["messages"])==2
    req("POST",task+"/accept","water",json={})
    req("POST",task+"/complete","water",409,json={"completion_note":"Earlier proof does not count."})
    req("POST",task+"/atr-proof","water",files={"file":("fresh.png",PHOTO,"image/png")})
    req("POST",task+"/complete","water",json={"completion_note":"Fresh inspection done."})
    req("POST",branch+"/approve-resolve","central",json={"completion_note":"Fresh proof reviewed."})
    req("POST",f"/api/grievances/{second['gid']}/feedback",
        json={"decision":"DISPUTE","receipt_token":second["receipt"],"note":"Still leaking."})
    assert db.execute("SELECT incident_id,dispute_count FROM grievances WHERE grievance_id=%s",(second["gid"],)).fetchone()=={
        "incident_id":split["incident_id"],"dispute_count":2,
    }


def test_transfer_limit_and_protected_public_projection(lab):
    _,db,req,member=lab
    normal=member()
    base=f"/api/officer/incidents/{normal['code']}"
    task=req("POST",base+"/dispatch","central",json={"department_id":"D002","instructions":"Synthetic area inspection."}).json()["orders"][0]["id"]
    req("POST",f"/api/officer/work-orders/{task}/return","water",422,json={"reason":" "})
    returned=req("POST",f"/api/officer/work-orders/{task}/return","water",json={"reason":"Wrong field jurisdiction."}).json()
    assert returned["transfer_count"]==1
    req("GET",f"/api/officer/work-orders/{task}","water",403)
    transferred=req("POST",base+"/transfer","central",json={"department_id":"D001","reason":"Needs district coordination."}).json()
    assert transferred["transfer_count"]==2 and transferred["department_id"]=="D020"
    protected=member(sensitive=True)
    path=f"/api/officer/incidents/{protected['code']}"
    detail = req("GET", path, "central", params={"review_summary": "true"}).json()
    assert not detail.get("restricted_review")
    assert detail["members"][0]["grievance_id"] == protected["gid"]
    queue = req("GET", "/api/officer/incidents/sensitive-disputes", "central",
                params={"search": protected["gid"]}).json()["incidents"]
    assert queue[0]["incident_code"] == protected["code"]
    general = req("GET", "/api/officer/incidents/human-queue", "central",
                  params={"search": protected["gid"]}).json()["incidents"]
    assert general == queue
    req("GET", "/api/officer/incidents/human-queue", "water", 403,
        params={"search": protected["gid"]})
    req("GET", path, "water", 403)
    assigned = req("POST", path+"/dispatch", "central",
                   json={"department_id":"D002","instructions":"Review the assigned field task."}).json()["orders"][0]
    assert assigned["department_id"] == "D002"
    assert db.execute("SELECT is_redacted FROM incident_work_orders WHERE id=%s", (assigned["id"],)).fetchone()["is_redacted"]
    public=req("GET",f"/api/grievances/{protected['gid']}").json()
    assert public["category_id"] is None and public["scrubbed_summary"] is None and public["resolution_photos"]==[]
    private=req("POST",f"/api/grievances/{protected['gid']}/private-status",json={"receipt_token":protected["receipt"]}).json()
    assert private["category_id"]=="C017"


def test_incident_lane_router_and_takeover_fence(lab, monkeypatch):
    _,db,req,member=lab
    mixed=member(lane=None)
    other=member(parent=mixed["id"],lane=None)
    ai=member(lane="AI_LANE")
    db.execute("UPDATE grievances SET intake_confidence='LOW' WHERE grievance_id=%s",(other["gid"],))
    db.commit()
    monkeypatch.setenv("NIVARAN_INCIDENT_DESKS","1")
    monkeypatch.setenv("DATABASE_URL",DSN)
    monkeypatch.setenv("LANGFUSE_ENABLED","0")
    for directory in ("routing-worker","resolution-worker"):
        monkeypatch.syspath_prepend(str(ROOT/"services"/directory))
    def load(directory):
        spec=importlib.util.spec_from_file_location(f"desk_{directory}",ROOT/"services"/directory/"worker.py")
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    router=load("routing-worker")
    router._route_rows(db,[(None,{"grievance_id":other["gid"]})])
    db.commit()
    with db.cursor() as cursor:
        cursor.execute("SELECT DISTINCT routing_lane FROM grievances WHERE incident_id=%s",(mixed["id"],))
        assert [r["routing_lane"] for r in cursor.fetchall()]==["HUMAN_QUEUE"]
    human=req("GET","/api/officer/incidents/human-queue","central").json()["incidents"]
    oversight=req("GET","/api/officer/incidents/ai-handled","central").json()["incidents"]
    assert mixed["code"] in {x["incident_code"] for x in human}
    assert ai["code"] not in {x["incident_code"] for x in human}
    assert ai["code"] in {x["incident_code"] for x in oversight}
    path=f"/api/officer/incidents/{ai['code']}/takeover"
    req("POST",path,"water",403,json={"reason":"Human review is needed"})
    req("POST",path,"central",json={"reason":"Human review is needed"})
    resolver=load("resolution-worker")
    assert resolver.resolve_grievance(ai["gid"],force=True) is None


@pytest.mark.parametrize("scenario", ["note_only", "citizen_photo", "dispute"])
def test_department_evidence_through_judge_and_citizen(lab, scenario, monkeypatch):
    if os.getenv("NIVARAN_AGENT_WORKFLOW") != "1":
        pytest.skip("enabled judge worker required")
    from domain.attachment_store import get_attachment_store

    _, db, req, member = lab
    case = member()
    citizen_id = db.execute(
        "INSERT INTO citizens(email,password_hash,is_verified) VALUES (%s,'fixture-only',true) RETURNING citizen_id",
        (f"{uuid.uuid4().hex}@example.test",),
    ).fetchone()["citizen_id"]
    db.execute(
        "UPDATE grievances SET citizen_id=%s,privacy_mode='IDENTIFIED' WHERE grievance_id=%s",
        (citizen_id, case["gid"]),
    )
    if scenario == "citizen_photo":
        before = PHOTO
        key = get_attachment_store().save(case["gid"], before, "image/png")
        db.execute(
            """INSERT INTO grievance_attachments(id,grievance_id,storage_key,mime_type,size_bytes,kind)
               VALUES (gen_random_uuid(),%s,%s,'image/png',%s,'citizen')""",
            (case["gid"], key, len(before)),
        )
    db.commit()

    worker_path = ROOT / "services/judge-worker/worker.py"
    worker_spec = importlib.util.spec_from_file_location("proof_judge_worker", worker_path)
    judge = importlib.util.module_from_spec(worker_spec)
    worker_spec.loader.exec_module(judge)
    claim = judge.claim
    receipt = {"receipt_token": case["receipt"]}
    grievance = f"/api/grievances/{case['gid']}"

    def status():
        return req("POST", grievance + "/private-status", json=receipt).json()

    def email_statuses():
        db.commit()
        return [
            row["status"] for row in db.execute(
                """SELECT payload->>'status' AS status FROM outbox_events
                   WHERE aggregate_id=%s AND event_type='CITIZEN_EMAIL' ORDER BY created_at""",
                (case["gid"],),
            )
        ]

    def complete(incident_code, photo_required, milestones_before):
        base = f"/api/officer/incidents/{incident_code}"
        incident_id = req("GET", base, "central").json()["incident"]["incident_id"]
        monkeypatch.setattr(judge, "claim", lambda conn, event_type: claim(conn, event_type, aggregate_id=incident_id))
        work_id = req("POST", base + "/dispatch", "central", json={
            "department_id": "D002", "instructions": "Repair the leaky valve and check for drips.",
        }).json()["orders"][0]["id"]
        path = f"/api/officer/work-orders/{work_id}"
        req("POST", path + "/accept", "water", json={})
        assert status()["current_stage"] == "work"
        view = req("GET", path, "water").json()["orders"][0]
        assert view["proof_required"] is photo_required and not view["proof_ready"]
        note = {"completion_note": "Replaced valve seal and verified no drips under normal pressure."}
        if photo_required:
            req("POST", path + "/complete", "water", 409, json=note)
            req("POST", path + "/atr-proof", "water", files={"file": ("repair.png", fixture_photo((25, 90, 170)), "image/png")})
        submitted = req("POST", path + "/complete", "water", json=note).json()
        assert submitted["status"] == "PENDING_VERIFICATION"
        assert status()["current_stage"] == "verification"
        assert email_statuses() == milestones_before
        assert judge.run_once(fixture={
            "verdict": "PASS", "confidence": .98, "matched_items": ["assigned-work"], "mismatch_reason": None,
        })
        assert req("GET", path, "water").json()["orders"][0]["status"] == "VERIFIED_PASS"
        assert status()["current_stage"] == "addressal_approval"
        assert email_statuses() == milestones_before
        req("POST", base + "/approve-resolve", "central", json=note)
        assert status()["status"] == "RESOLVED_PENDING_ACK"
        assert bool(status()["resolution_photos"]) is photo_required
        assert email_statuses() == [*milestones_before, "RESOLVED_PENDING_ACK"]

    complete(case["code"], scenario == "citizen_photo", [])
    if scenario == "dispute":
        req("POST", grievance + "/feedback", json={**receipt, "decision": "DISPUTE", "note": "The valve started leaking again."})
        reopened = db.execute(
            "SELECT i.incident_code FROM incidents i JOIN grievances g USING(incident_id) WHERE g.grievance_id=%s",
            (case["gid"],),
        ).fetchone()["incident_code"]
        complete(reopened, True, ["RESOLVED_PENDING_ACK"])
    req("POST", grievance + "/feedback", json={**receipt, "decision": "CONFIRM"})
    assert status()["status"] == "CLOSED"
    assert email_statuses() == ["RESOLVED_PENDING_ACK"] * (2 if scenario == "dispute" else 1) + ["CLOSED"]


def test_delayed_routing_retries_the_same_job(lab):
    if os.getenv("NIVARAN_AGENT_WORKFLOW") != "1":
        pytest.skip("requires incident worker schema")
    from psycopg.types.json import Jsonb
    from services.tools.handoffs import scan_handoffs

    _, db, req, member = lab
    case = member(lane=None)
    db.execute("UPDATE incidents SET routing_lane=NULL,provisional=true,updated_at=now()-interval '8 minutes' WHERE incident_id=%s",
               (case["id"],))
    db.execute(
        """INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload,status,retry_count)
           VALUES (%s,'grievance.submitted','GRIEVANCE',%s,%s,'FAILED',3)""",
        (f"fixture-handoff:{case['gid']}", case["gid"], Jsonb({"grievance_id": case["gid"]})),
    )
    db.commit()
    scan_handoffs(db)
    scan_handoffs(db)
    alerts = db.execute(
        "SELECT count(*) AS n FROM audit_logs WHERE incident_id=%s AND action='sla.handoff_delayed'", (case["id"],),
    ).fetchone()
    assert alerts["n"] == 1
    db.commit()
    watch = req("GET", "/api/officer/incidents/sla-watchlist", "central", params={"search":case["gid"]}).json()
    assert watch["incidents"][0]["handoff_stage"] == "ROUTING"
    assert watch["incidents"][0]["handoff_delayed"]
    path = f"/api/officer/incidents/{case['code']}/retry-handoff"
    req("POST",path,"water",403,json={"reason":"Fixture scope check"})
    req("POST",path,"central",json={"reason":"Retry failed ingestion after the worker returned"})
    req("POST",path,"central",409,json={"reason":"A ready job must not be duplicated"})
    job = db.execute(
        "SELECT status,retry_count FROM outbox_events WHERE idempotency_key=%s",
        (f"fixture-handoff:{case['gid']}",),
    ).fetchall()
    assert job == [{"status": "PENDING", "retry_count": 0}]
    db.execute(
        "UPDATE outbox_events SET status='SENT',sent_at=now()-interval '6 minutes' WHERE idempotency_key=%s",
        (f"fixture-handoff:{case['gid']}",),
    )
    db.commit()
    req("POST",path,"central",json={"reason":"Broker accepted event but routing did not advance"})
    req("POST",path,"central",409,json={"reason":"The replay already uses the original event"})


def test_demo_publish_never_exposes_unapproved_incident_members(lab, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers.public_ai_logs import router

    _, db, req, member = lab
    published = member()
    private = member()
    mixed = member()
    member(parent=mixed["id"])
    monkeypatch.setenv("DATABASE_URL", DSN)
    monkeypatch.setenv("NIVARAN_PUBLIC_DEMO_CASE_IDS", f"{published['gid']},{mixed['gid']}")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        root = "/api/public/ai-logs/"
        rows = client.get(root + "recent").json()["grievances"]
        assert {row["grievance_code"] for row in rows} == {published["gid"],mixed["gid"]}
        assert client.get(root + published["code"]).status_code == 200
        assert client.get(root + private["gid"]).status_code == 404
        mixed_log = client.get(root + mixed["gid"])
        assert mixed_log.status_code == 200
        assert mixed_log.json()["grievance"]["incident_code"] is None
    req("GET", f"/api/officer/incidents/{private['code']}", "central")
    req("GET", f"/api/officer/incidents/{private['code']}", "water", 403)


def test_fresh_authorized_mock_action_and_sensitive_gate(lab, monkeypatch):
    if os.getenv("NIVARAN_AGENT_WORKFLOW") != "1":
        pytest.skip("enabled planner worker required")
    from services.tools.policy import route

    _, db, req, member = lab
    monkeypatch.setenv("DEMO_RESOLUTION_ENABLED", "1")
    marker = uuid.uuid4().hex[:10]
    taluka = db.execute(
        """SELECT t.taluka_name FROM talukas t WHERE NOT EXISTS(
               SELECT 1 FROM incidents i WHERE i.taluka_id=t.taluka_id AND i.category_id='C003'
                   AND i.status NOT IN ('CLOSED','RESOLVED','RESOLVED_PENDING_ACK'))
           ORDER BY t.taluka_id LIMIT 1"""
    ).fetchone()["taluka_name"]
    draft = req("POST", "/api/intake/session/start", json={
        "channel":"WEB", "message_id":str(uuid.uuid4()), "language_code":"en",
        "text": (f"The Nanded municipal Water Supply Department lists a wrong public helpline for pipeline leakage "
                 f"near the {taluka} taluka riverside training kiosk {marker}. This civic complaint concerns the official "
                 f"department contact listing only. Please correct the public directory. QA reference {marker}."),
    }).json()
    path = f"/api/intake/session/{draft['draft_id']}"
    params = {"stream_token":draft["stream_token"]}
    if draft["status"] != "AWAITING_CONFIRM":
        draft = req("POST", path+"/reply", params=params, json={
            "message_id":str(uuid.uuid4()), "text":"The municipal Water Supply pipeline leakage helpline is incorrect. "
                   f"Location is the riverside training kiosk {marker} in {taluka} taluka. Proceed with no photos.",
        }).json()
    if draft["status"] == "NEEDS_INFO":
        draft = req("POST", path+"/attachments/skip", params=params).json()
    if draft["draft_card"]["category_id"] not in (None, "C003"):
        draft = req("PATCH", path+"/edit", params=params, json={"category_id":"C003"}).json()
    assert draft["status"] == "AWAITING_CONFIRM", (draft["status"], draft["missing_required_fields"])
    result = req("POST", path+"/confirm", params=params).json()
    gid = result["grievance_id"]
    monkeypatch.syspath_prepend(str(ROOT / "services/enrichment-worker"))
    enrich = load_fixture_worker("enrichment-worker")
    event = db.execute(
        "SELECT event_id,payload FROM outbox_events WHERE aggregate_id=%s AND event_type='grievance.submitted'",
        (gid,),
    ).fetchone()
    import json

    enrich._get_local_pipeline().process_event(
        db, enrich.parse_event(json.dumps(event["payload"])), message_id=str(event["event_id"]),
    )
    grievance = db.execute(
        "SELECT incident_id,category_id,context_health,intake_confidence FROM grievances WHERE grievance_id=%s", (gid,),
    ).fetchone()
    assert grievance["category_id"] == "C003" and grievance["context_health"] in {"OK", "NOVEL_CASE"}, grievance
    db.execute("INSERT INTO demo_service_directory VALUES (%s,%s)", (marker,"000-000-0000"))
    db.execute(
        "INSERT INTO demo_resolution_authorizations(grievance_id,entry_id,approved_phone) VALUES (%s,%s,%s)",
        (gid,marker,"000-000-0001"),
    )
    row = db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(grievance["incident_id"],)).fetchone()
    assert row["member_count"] == 1, "Use an isolated directory fixture with no matching prior incident"
    assert route(db, row)
    db.commit()

    planner = load_fixture_worker("planner-worker")
    original_claim = planner.claim

    def claim_this_case(conn, event_type):
        return original_claim(conn, event_type, aggregate_id=str(grievance["incident_id"]))

    monkeypatch.setattr(planner, "claim", claim_this_case)
    fixture = None if os.getenv("NIVARAN_TEST_LIVE_PLANNER") == "1" else {
        "plan_summary":"Correct the authorized test directory listing only.",
        "confidence":.98,"reason_code":"AUTHORIZED_MOCK_CORRECTION",
        "tool_calls":[{"tool":"auto_resolve_informational","catalog_reference_ids":[marker],
                       "resolution_text":"Correct synthetic helpline listing."}],
        "verification_brief":None,
    }
    eligible = grievance["intake_confidence"] == "HIGH"
    if fixture:
        # Supply a known eligible input for the deterministic executor regression.
        db.execute("UPDATE grievances SET intake_confidence='HIGH' WHERE grievance_id=%s",(gid,))
        db.commit()
        eligible = True
    assert planner.run_once(fixture=fixture)
    new_phone = "000-000-0001" if eligible else "000-000-0000"
    assert db.execute("SELECT public_phone FROM demo_service_directory WHERE entry_id=%s",(marker,)).fetchone() == {
        "public_phone":new_phone,
    }
    assert not planner.run_once(fixture=fixture)
    if eligible:
        assert req("GET", f"/api/grievances/{gid}").json()["status"] == "RESOLVED_PENDING_ACK"
        req("POST", f"/api/grievances/{gid}/feedback", json={
            "receipt_token":result["receipt_token"],"decision":"CONFIRM",
        })
        assert req("GET", f"/api/grievances/{gid}").json()["status"] == "CLOSED"
    else:
        assert db.execute("SELECT routing_lane FROM incidents WHERE incident_id=%s",
                          (grievance["incident_id"],)).fetchone() == {"routing_lane":"HUMAN_QUEUE"}

    protected = member(sensitive=True)
    protection = db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(protected["id"],)).fetchone()
    assert route(db, protection)
    assert db.execute("SELECT routing_lane FROM incidents WHERE incident_id=%s",(protected["id"],)).fetchone() == {
        "routing_lane":"HUMAN_QUEUE",
    }
    assert db.execute("SELECT 1 FROM outbox_events WHERE aggregate_id=%s AND event_type='INCIDENT_PLANNER_REQUESTED'",
                      (str(protected["id"]),)).fetchone() is None


def load_fixture_worker(name):
    directory = ROOT / "services" / name
    sys.path.insert(0, str(directory))
    try:
        spec = importlib.util.spec_from_file_location(f"fixture_{name}", directory / "worker.py")
        worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(worker)
        return worker
    finally:
        sys.path.remove(str(directory))


def test_citizen_can_send_uncertain_location_to_addressal(lab):
    from services.tools.policy import route

    _, db, req, _ = lab
    draft = req("POST", "/api/intake/session/start", json={
        "channel": "WEB", "message_id": str(uuid.uuid4()), "language_code": "en",
        "text": "A public water pipeline is leaking in Nanded taluka. I do not know the exact place.",
    }).json()
    path = f"/api/intake/session/{draft['draft_id']}"
    params = {"stream_token": draft["stream_token"]}
    assert {"location_spot", "broad_location_locality"} & set(draft["missing_required_fields"])
    req("POST", path + "/confirm", code=409, params=params)
    review = req("POST", path + "/location-review", params=params).json()
    assert review["status"] == "AWAITING_CONFIRM" and review["needs_location_triage"]
    assert not review["draft_card"]["nearby_landmark"] and not review["draft_card"]["address"]
    gid = req("POST", path + "/confirm", params=params).json()["grievance_id"]
    case = db.execute("UPDATE grievances SET context_health='OK' WHERE grievance_id=%s RETURNING incident_id",
                      (gid,)).fetchone()
    record = db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(case["incident_id"],)).fetchone()
    assert route(db, record)
    db.commit()
    entry = req("GET", f"/api/officer/incidents/{record['incident_code']}", "central").json()
    assert entry["incident"]["routing_lane"] == "HUMAN_QUEUE"
    assert entry["members"][0]["routing_reason_code"] == "UNMAPPED_LOCATION_TRIAGE"
    assert not entry["orders"]
    db.execute("UPDATE grievances SET needs_location_triage=false WHERE grievance_id=%s",(gid,))
    previous = db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(case["incident_id"],)).fetchone()
    assert route(db, previous)
    assert db.execute("SELECT routing_lane FROM incidents WHERE incident_id=%s",
                      (case["incident_id"],)).fetchone() == {"routing_lane":"HUMAN_QUEUE"}


def test_overdue_verification_can_move_to_manually_approved_work(lab):
    if os.getenv("NIVARAN_AGENT_WORKFLOW") != "1":
        pytest.skip("enabled judge worker required")

    _, db, req, member = lab
    case = member()
    incident = f"/api/officer/incidents/{case['code']}"
    order = req("POST", incident + "/dispatch", "central", json={
        "department_id": "D002", "instructions": "Inspect and repair the synthetic field valve.",
    }).json()["orders"][0]
    work = f"/api/officer/work-orders/{order['id']}"
    req("POST", work + "/accept", "water", json={})
    note = {"completion_note": "Replaced seal and observed no leak under operating pressure."}
    req("POST", work + "/complete", "water", json=note)
    fallback = incident + "/review-delayed-verification"
    req("POST", fallback, "central", 409, json={"reason": "Verifier still within its window"})
    db.execute(
        "UPDATE incident_work_orders SET updated_at=now()-interval '8 minutes' WHERE id=%s", (order["id"],),
    )
    db.commit()
    detail = req("GET", incident, "central").json()
    assert detail["incident"]["handoff_stage"] == "VERIFICATION"
    assert detail["incident"]["handoff_delayed"]
    req("POST", fallback, "water", 403, json={"reason": "Department cannot bypass review"})
    req("POST", fallback, "central", json={"reason": "Judge is delayed. Review the original work log manually."})
    req("POST", fallback, "central", 409, json={"reason": "Already moved to officer review"})
    detail = req("GET", incident, "central").json()
    assert detail["orders"][0]["status"] == "WORK_COMPLETED"
    assert detail["orders"][0]["completion_note"] == note["completion_note"]
    assert detail["incident"]["status"] == "READY_FOR_CENTRAL_APPROVAL"
    req("POST", incident + "/approve-resolve", "central", json=note)
    assert req("GET", f"/api/grievances/{case['gid']}").json()["status"] == "RESOLVED_PENDING_ACK"


def test_related_incident_link_is_audited_and_leaves_receipts_in_place(lab):
    _, db, req, member = lab
    first, second, protected = member(), member(), member(sensitive=True)
    route = f"/api/officer/incidents/{first['code']}/related-incidents"
    payload = {"incident_code": second["code"], "reason": "Reports were confirmed to describe the same field location."}
    req("POST", route, "water", 403, json=payload)
    req("POST", route, "central", json=payload)
    req("POST", f"/api/officer/incidents/{second['code']}/related-incidents", "central",
        json={**payload, "incident_code": first["code"]})
    req("POST", route, "protected_central", 409, json={**payload, "incident_code": protected["code"]})
    detail = req("GET", f"/api/officer/incidents/{first['code']}", "central").json()
    assert [item["incident_code"] for item in detail["related_incidents"]] == [second["code"]]
    assert [item["grievance_id"] for item in detail["members"]] == [first["gid"]]
    assert sum(item["action"] == "officer.incident_related_link" for item in detail["audit"]) == 1


def test_addressal_officer_can_approve_protected_completion(lab):
    _, db, req, member = lab
    case = member(sensitive=True)
    incident = f"/api/officer/incidents/{case['code']}"
    assigned = req("POST", incident + "/dispatch", "central", json={
        "department_id": "D020", "instructions": "Synthetic confidential review.",
    }).json()["orders"][0]
    # Stand in for the coordination team's completed work. This test exercises
    # the central authorization and citizen acknowledgement boundaries.
    db.execute("UPDATE incident_work_orders SET status='WORK_COMPLETED' WHERE id=%s", (assigned["id"],))
    db.commit()
    note = {"completion_note": "The designated reviewer confirmed the synthetic outcome."}
    req("POST", incident + "/approve-resolve", "water", 403, json=note)
    req("POST", incident + "/approve-resolve", "central", json=note)
    state = req("POST", f"/api/grievances/{case['gid']}/private-status",
                json={"receipt_token": case["receipt"]}).json()
    assert state["status"] == "RESOLVED_PENDING_ACK"
    closed = req("POST", f"/api/grievances/{case['gid']}/feedback",
                 json={"decision": "CONFIRM", "receipt_token": case["receipt"]}).json()
    assert closed["status"] == "CLOSED"


def test_website_contact_snapshot_only_reaches_the_assigned_officer(lab):
    api, db, req, _ = lab
    email = f"contact-{uuid.uuid4().hex}@example.test"
    password = "LocalTesting123"
    name, mobile = "Contact Fixture", "+919810123456"
    req("POST", "/api/citizen/signup/web", json={
        "email": email, "password": password, "full_name": name, "mobile_number": mobile,
    })
    signed_in = req("POST", "/api/citizen/login", json={"email": email, "password": password}).json()["token"]

    def file_case(*, authenticated, confidential=False):
        headers = {"Authorization": f"Bearer {signed_in}"} if authenticated else {}
        draft = api.post("/api/intake/session/start", headers=headers, json={
            "channel": "WEB", "message_id": str(uuid.uuid4()),
            "text": "Water pipe leaking near the central bus stand in Nanded taluka for 2 days.",
            "privacy_requested": confidential,
        }).json()
        path = f"/api/intake/session/{draft['draft_id']}"
        params = {"stream_token": draft["stream_token"]}
        if draft["status"] != "AWAITING_CONFIRM":
            req("POST", path + "/attachments/skip", params=params)
        return req("POST", path + "/confirm", params=params).json()["grievance_id"]

    normal, masked, guest = file_case(authenticated=True), file_case(authenticated=True, confidential=True), file_case(authenticated=False)
    contacts = db.execute(
        "SELECT * FROM grievance_citizen_contacts WHERE grievance_id=ANY(%s)", ([normal, masked, guest],),
    ).fetchall()
    assert contacts == [{"grievance_id": normal, "full_name": name, "mobile_number": mobile}]
    for gid in (normal, masked, guest):
        public = req("GET", f"/api/grievances/{gid}").text
        assert name not in public and mobile not in public
        assert not db.execute(
            """SELECT 1 FROM outbox_events WHERE aggregate_id=%s
               AND (position(%s in payload::text)>0 OR position(%s in payload::text)>0)""",
            (gid, name, mobile),
        ).fetchone()
    # Exercise the genuine assignment route while keeping this test independent
    # of enrichment/model configuration and the background work queue.
    incident = db.execute(
        """UPDATE incidents SET status='IN_REVIEW',routing_lane='HUMAN_QUEUE'
           WHERE incident_id=(SELECT incident_id FROM grievances WHERE grievance_id=%s)
           RETURNING incident_code,incident_id""", (normal,),
    ).fetchone()
    db.commit()
    detail_url = f"/api/officer/incidents/{incident['incident_code']}"
    assert name not in req("GET", detail_url, "central").text
    work = req("POST", detail_url + "/dispatch", "central", json={
        "department_id": "D002", "instructions": "Check the leak by the bus stand.",
    }).json()["orders"][0]["id"]
    work_url = f"/api/officer/work-orders/{work}"
    assigned = req("GET", work_url, "water")
    assert assigned.headers["Cache-Control"] == "private, no-store"
    assert assigned.json()["citizen_contacts"] == [{
        "grievance_id": normal, "state": "AVAILABLE", "full_name": name, "mobile_number": mobile,
    }]
    req("GET", work_url, "roads", 403)
    # Later policy or triage protection must hide previously captured contacts.
    db.execute("UPDATE grievances SET identity_hiding=true WHERE grievance_id=%s", (normal,))
    db.commit()
    protected = req("GET", work_url, "water")
    assert protected.json()["citizen_contacts"][0]["state"] == "WITHHELD"
    assert name not in protected.text and mobile not in protected.text


def test_grouped_policy_handoff_updates_new_member_without_enqueuing_planner(lab, monkeypatch):
    from nivaran_catalog import live_policy
    from services.tools import policy, policy_runtime

    _, db, _, member = lab
    parent = member()
    incoming = member(parent=parent["id"])
    monkeypatch.setattr(live_policy, "enabled", lambda: True)
    monkeypatch.setattr(policy_runtime, "assert_incident_current", lambda *_: False)

    db.execute("UPDATE grievances SET status='SUBMITTED',routing_reason_code=NULL WHERE grievance_id=%s",
               (incoming["gid"],))
    row = db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE", (parent["id"],)).fetchone()
    assert policy.route(db, row)
    state = db.execute("""
        SELECT status,routing_lane,routing_reason_code FROM grievances WHERE grievance_id=%s
    """, (incoming["gid"],)).fetchone()
    assert state == {"status": "IN_REVIEW", "routing_lane": "HUMAN_QUEUE", "routing_reason_code": "INCIDENT_POLICY_REVIEW"}
    assert not db.execute(
        "SELECT 1 FROM outbox_events WHERE aggregate_id=%s AND event_type='INCIDENT_PLANNER_REQUESTED'",
        (str(parent["id"]),),
    ).fetchone()
    assert policy.route(db, row)
    audits = db.execute(
        """SELECT reason_code FROM audit_logs WHERE grievance_id=%s AND action='comp3.routed'""",
        (incoming["gid"],),
    ).fetchall()
    assert audits == [{"reason_code": "INCIDENT_POLICY_REVIEW"}]
