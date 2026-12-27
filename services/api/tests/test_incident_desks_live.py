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
def fixture_photo():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0)
    pixels = (b"\x00" + bytes((208, 220, 225)) * 64) * 64
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


PHOTO = fixture_photo()
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def lab(monkeypatch):
    import psycopg
    from psycopg.rows import dict_row
    from guards.officer_auth import OfficerPrincipal, issue_token

    assert urlsplit(URL).hostname in ("localhost", "127.0.0.1")
    assert urlsplit(DSN).hostname in ("localhost", "127.0.0.1") and urlsplit(DSN).path == "/nivaran_desk"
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

        def member(*, parent=None, sensitive=False, lane="HUMAN_QUEUE", taluka=None):
            from nivaran_contracts import hash_token
            from psycopg.types.json import Jsonb

            gid=f"GRV-2026-{uuid.uuid4().int % 900000+100000}"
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
    req("POST",water+"/complete","water",409,json={"completion_note":"Inspection reported complete"})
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
    _,_,req,member=lab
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
    req("GET",path,"central",403)
    req("GET",path,"protected_central")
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
