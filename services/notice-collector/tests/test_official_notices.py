"""Offline collector and full workflow coverage. Database tests require a local fixture."""
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
from random import Random
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest
from psycopg.rows import dict_row

from nivaran_contracts import hash_token
from nivaran_contracts.agent_tools import PlannerResult
from nivaran_contracts.notices import IST, NoticeResolution, official_url
from nivaran_db.conn import connect

# This command-line component has sibling modules named fixtures/store.
# Load its own fixtures explicitly; other suites may import a namespace with that name.
import sys
_SOURCE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(_SOURCE))
_fixture_spec=importlib.util.spec_from_file_location('fixtures',_SOURCE/'fixtures.py')
_fixture_module=importlib.util.module_from_spec(_fixture_spec)
sys.modules['fixtures']=_fixture_module
_fixture_spec.loader.exec_module(_fixture_module)
from fixtures import FIXTURE_ID, fixture_documents
from store import grounded_dates
from services.tools import notice_read
from services.tools.notice_resolution import resolve_notice

DSN = os.getenv("NIVARAN_NOTICE_TEST_DSN")
API = os.getenv("NIVARAN_NOTICE_TEST_URL")
ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("official_notice_worker", ROOT / "services/notice-collector/worker.py")
_worker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_worker)
execute_run = _worker.execute_run
run_once = _worker.run_once


def test_grounds_marathi_dates():
    from nivaran_contracts.notices import NoticeSummary

    text = "Transport notice\n०७/०१/२०२६ to ३१/१२/२०२७"
    summary = NoticeSummary(
        title="Transport notice", is_citizen_relevant=True, confidence=.95,
        effective_from="2026-01-07", valid_until="2027-12-31",
    )
    assert text == "Transport notice\n०७/०१/२०२६ to ३१/१२/२०२७"
    assert grounded_dates(text, summary)


@pytest.fixture
def db(monkeypatch):
    if not DSN:
        pytest.skip("A local notice fixture database is required")
    url=urlsplit(DSN)
    assert url.hostname in {"127.0.0.1","::1"} and url.path=="/nivaran_notices"
    monkeypatch.setenv("DATABASE_URL",DSN)
    monkeypatch.setenv("NIVARAN_OFFICIAL_NOTICES","1")
    notice_read._CACHE.clear()
    with connect() as connection:
        connection.row_factory=dict_row
        yield connection
        connection.rollback()
    notice_read._CACHE.clear()


@pytest.fixture
def api():
    if not API:
        pytest.skip("A loopback notice fixture API is required")
    assert urlsplit(API).hostname=="127.0.0.1"
    with httpx.Client(base_url=API,timeout=12) as client:
        yield client


def active_notice(db):
    return db.execute("""SELECT * FROM official_dept_notices WHERE source_id=%s
                         AND item_key='rationing' AND status='ACTIVE'""",(FIXTURE_ID,)).fetchone()


def test_department_publishes_and_sees_addressal_approved_notices(db, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from guards.officer_auth import OfficerPrincipal, issue_token
    from routers.official_notices import router

    monkeypatch.setenv("OFFICER_JWT_SECRET", "local-notice-test")
    application = FastAPI()
    application.include_router(router)
    base = "/api/officer/official-notices"
    suffix = uuid4().hex

    def headers(role, department=None, area=None):
        officer = OfficerPrincipal(suffix, f"fixture-{role}", role, department, area, False)
        return {"Authorization": f"Bearer {issue_token(officer)}"}

    electricity = headers("OFFICER", "D005", "T015")
    water = headers("OFFICER", "D002")
    central = headers("RESOLVING_OFFICER")
    day = datetime.now(IST).date().isoformat()
    match = f"fixture{suffix[:8]} maintenance"
    summary = {
        "is_citizen_relevant": True, "confidence": 1, "title": f"Synthetic lighting schedule {suffix[:8]}",
        "notice_type": "OUTAGE_NOTICE", "summary_en": "A synthetic test of lighting maintenance.",
        "department_ids": ["D005"], "taluka_scope": ["T015"],
        "effective_from": day, "valid_until": day, "citizen_next_steps": ["Check the schedule."],
    }
    payload = {
        "source_url": f"https://www.mahadiscom.in/fixture/{suffix}",
        "match_terms": [match], "summary": summary,
    }
    with TestClient(application) as client:
        assert client.get(base, headers=electricity).json()["department_publication_available"] is True
        assert client.get(base, headers=water).json()["department_publication_areas"] is None
        assert client.post(base + "/department", headers=water, json=payload).status_code == 422
        response = client.post(base + "/department", headers=electricity, json=payload)
        assert response.status_code == 201, response.text
        published = response.json()
        assert published["status"] == "ACTIVE" and published["auto_resolve_eligible"]
        assert client.post(base + "/department", headers=electricity, json=payload).json()["notice_id"] == published["notice_id"]
        assert published["notice_id"] in {item["notice_id"] for item in notice_read.read_official_notices(
            "D005", "C009", "T015", f"When is the {match}?", fresh=True,
        )}
        unlinked = {"summary": summary, "match_terms": [match]}
        response = client.post(base + "/department", headers=electricity, json=unlinked)
        assert response.status_code == 201, response.text
        assert response.json()["status"] == "ACTIVE" and response.json()["auto_resolve_eligible"]
        unlinked_id = response.json()["notice_id"]
        assert client.post(base + "/department", headers=electricity,
                           json={**unlinked, "source_url": " "}).json()["notice_id"] == unlinked_id
        assert unlinked_id not in {item["notice_id"] for item in notice_read.read_official_notices(
            "D005", "C009", "T015", f"When is the {match}?", fresh=True,
        )}
        assert unlinked_id in {item["notice_id"] for item in notice_read.read_official_notices(
            "D005", "C009", "T015", "When will power return during the scheduled outage?", fresh=True,
        )}

        uploaded = client.post(base + "/uploads", headers=central, data={"title": "Synthetic central circular"},
                               files={"file": ("central.txt", "Synthetic circular", "text/plain")})
        assert uploaded.status_code == 202, uploaded.text
        db.execute("""INSERT INTO department_notice_sources (source_id,issuer,department_ids,enabled,source_kind)
                      VALUES ('officer-upload','Officer circular','{}',true,'UPLOAD') ON CONFLICT DO NOTHING""")
        notice_id = str(db.execute(
            """INSERT INTO official_dept_notices
               (source_id,item_key,revision,run_id,content_sha256,title,department_ids,taluka_scope,status)
               VALUES ('officer-upload',%s,1,%s,%s,'Synthetic central circular',ARRAY['D005'],ARRAY['T015'],'PENDING_REVIEW')
               RETURNING notice_id""",
            (suffix, uploaded.json()["run_id"], suffix),
        ).fetchone()["notice_id"])
        db.commit()

        def department_ids(token):
            response = client.get(base, headers=token)
            assert response.status_code == 200, response.text
            return {item["notice_id"] for item in response.json()["notices"]}

        assert published["notice_id"] in department_ids(electricity)
        assert unlinked_id in department_ids(electricity)
        assert notice_id not in department_ids(electricity)
        review = client.post(f"{base}/{notice_id}/review", headers=central,
                             json={"decision": "APPROVE", "reason": "Synthetic review", "summary": summary})
        assert review.status_code == 200, review.text
        assert notice_id in department_ids(electricity)
        assert {notice_id, published["notice_id"]}.isdisjoint(department_ids(water))
        published_path = f"{base}/department/{published['notice_id']}"
        assert client.delete(published_path, headers=water).status_code == 404
        assert client.delete(published_path, headers=headers("OFFICER", "D005", "T001")).status_code == 404
        assert client.delete(f"{base}/department/{notice_id}", headers=electricity).status_code == 404
        visible = client.get(base, headers=electricity).json()["notices"]
        assert next(item for item in visible if item["notice_id"] == published["notice_id"])["can_delete"]
        for _ in range(2):
            revoked = client.delete(published_path, headers=electricity)
            assert revoked.status_code == 200 and revoked.json()["status"] == "REVOKED"
        visible = client.get(base, headers=electricity).json()["notices"]
        withdrawn = next(item for item in visible if item["notice_id"] == published["notice_id"])
        assert not withdrawn["can_delete"] and not withdrawn["auto_resolve_eligible"]
        assert published["notice_id"] not in {item["notice_id"] for item in notice_read.read_official_notices(
            "D005", "C009", "T015", f"When is the {match}?", fresh=True,
        )}
        assert db.execute(
            """SELECT count(*) AS count FROM audit_logs
               WHERE action='notice.department_revoke' AND metadata->>'notice_id'=%s""",
            (published["notice_id"],),
        ).fetchone()["count"] == 1
        assert client.delete(f"{base}/department/{unlinked_id}", headers=electricity).status_code == 200
        assert unlinked_id not in {item["notice_id"] for item in notice_read.read_official_notices(
            "D005", "C009", "T015", "When will power return during the scheduled outage?", fresh=True,
        )}


def case(db, category="C004", department="D002", *, text="When is the published water rationing schedule in Nanded taluka?", sensitive=False):
    gid=f"GRV-2098-{uuid4().int % 800000 + 100000:06}"
    receipt=uuid4().hex+uuid4().hex
    row=db.execute(
        """INSERT INTO grievances(grievance_id,category_id,responsible_department_id,taluka_id,
                   scrubbed_summary,complaint_text,status,routing_lane,sensitive,identity_hiding,
                   privacy_mode,sla_due_at,context_health,intake_confidence)
           VALUES (%s,%s,%s,'T015',%s,%s,'IN_REVIEW','AI_LANE',%s,%s,'ANONYMOUS',
                   now()+interval '1 day','OK','HIGH') RETURNING incident_id""",
        (gid,category,department,text,text,sensitive,sensitive),
    ).fetchone()
    incident=db.execute(
        """UPDATE incidents SET member_count=1,routing_lane='AI_LANE',status='IN_REVIEW',
                  provisional=false WHERE incident_id=%s RETURNING *""",(row["incident_id"],),
    ).fetchone()
    db.execute("INSERT INTO receipt_tokens(grievance_id,token_hash,expires_at) VALUES (%s,%s,now()+interval '1 day')",
               (gid,hash_token(receipt)))
    return gid,receipt,incident


def test_addressal_retry_matches_category_free_outage_notice(db, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from guards.officer_auth import OfficerPrincipal, issue_token
    from routers.incident_desks import router as desks
    from routers.official_notices import router as notices

    monkeypatch.setenv("OFFICER_JWT_SECRET", "local-notice-retry-fixture")
    monkeypatch.setenv("NIVARAN_INCIDENT_DESKS", "1")
    monkeypatch.setenv("NIVARAN_AGENT_WORKFLOW", "1")
    monkeypatch.setenv("NIVARAN_POLICY_RUNTIME", "0")
    app = FastAPI()
    app.include_router(desks)
    app.include_router(notices)

    def headers(role, dept=None):
        return {"Authorization": "Bearer " + issue_token(OfficerPrincipal(
            "notice-retry-fixture", "notice-retry-fixture", role, dept, None, False,
        ))}

    marker = f"fixture{uuid4().hex[:8]} outage"
    question = f"When will electricity return during the scheduled {marker} in Nanded?"
    gid, _, i = case(db, "C015", "D007", text=question)
    db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE' WHERE incident_id=%s", (i["incident_id"],))
    db.execute("UPDATE grievances SET routing_lane='HUMAN_QUEUE',broad_location_taluka='Nanded' WHERE grievance_id=%s", (gid,))
    db.execute(
        """INSERT INTO incident_agent_memory(incident_id,work_round,brief_version,planner_result)
           VALUES (%s,%s,1,'{"reason_code":"FIRST_HANDOFF"}')""", (i["incident_id"],i["work_round"]),
    )
    db.commit()
    day = datetime.now(IST).date().isoformat()
    with TestClient(app) as client:
        published = client.post("/api/officer/official-notices/department", headers=headers("OFFICER", "D005"), json={
            "summary": {
                "title": f"Synthetic {marker}", "summary_en": "Power is scheduled to return at 4 p.m.",
                "notice_type": "OUTAGE_NOTICE", "department_ids": ["D005"], "taluka_scope": ["T015"],
                "effective_from": day, "valid_until": day, "citizen_next_steps": ["Check after 4 p.m."],
                "is_citizen_relevant": True, "confidence": 1,
            },
        })
        assert published.status_code == 201, published.text
        assert published.json()["auto_resolve_eligible"]
        notice_id = published.json()["notice_id"]
        path = f"/api/officer/incidents/{i['incident_code']}/rerun-planner"
        payload = {"department_id": "D005", "reason": "Correct the department for the outage enquiry"}
        assert client.post(path, headers=headers("OFFICER", "D005"), json=payload).status_code == 403
        queued = client.post(path, headers=headers("RESOLVING_OFFICER"), json=payload)
        assert queued.status_code == 202, queued.text
        assert client.post(path, headers=headers("RESOLVING_OFFICER"), json=payload).status_code == 409

    spec = importlib.util.spec_from_file_location("notice_retry_planner", ROOT / "services/planner-worker/worker.py")
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    original_claim = worker.claim
    monkeypatch.setattr(worker, "claim", lambda conn, kind: original_claim(conn, kind, aggregate_id=str(i["incident_id"])))
    original_plan = worker.plan

    def plan_with_checks(context, *, fixture):
        assert context["members"][0]["responsible_department_id"] == "D005"
        assert context["department_ids"] == ["D005"]
        assert notice_id in {n["notice_id"] for n in context["official_notices"]}
        return original_plan(context, fixture=fixture)

    monkeypatch.setattr(worker, "plan", plan_with_checks)
    fixture = {
        "plan_summary": "Answer from the published outage notice", "confidence": .99, "reason_code": "NOTICE_CANDIDATE",
        "tool_calls": [{"tool": "resolve_with_official_notice", "notice_ids": [notice_id],
                        "resolution_text": "Expected restoration at 4 p.m.", "citizen_next_steps": ["Check after 4 p.m."]}],
        "verification_brief": None,
    }
    assert worker.run_once(fixture=fixture)
    state = db.execute("SELECT status,responsible_department_id FROM grievances WHERE grievance_id=%s", (gid,)).fetchone()
    assert state == {"status": "RESOLVED_PENDING_ACK", "responsible_department_id": "D005"}
    versions = db.execute(
        "SELECT brief_version FROM incident_agent_memory WHERE incident_id=%s ORDER BY brief_version",
        (i["incident_id"],),
    ).fetchall()
    assert [row["brief_version"] for row in versions] == [1, 2]
    assert not notice_read.read_official_notices("D005", "C015", "T001", question, fresh=True)
    citation = db.execute(
        "SELECT citations->0 AS citation FROM official_notice_resolutions WHERE grievance_id=%s", (gid,),
    ).fetchone()["citation"]
    assert citation["notice_id"] == notice_id and citation["source_url"] is None

    _, _, physical = case(db, "C009", "D005", text=f"Power is still off after the published {marker}. When will it return?")
    action = NoticeResolution.model_validate(fixture["tool_calls"][0])
    assert resolve_notice(db, physical, action, .99, {
        "official_notices": [{"notice_id": notice_id, "revision": 1}],
    }) == "NOTICE_PHYSICAL_WORK_REQUIRED"
    with TestClient(app) as client:
        assert client.delete(f"/api/officer/official-notices/department/{notice_id}",
                             headers=headers("OFFICER", "D005")).status_code == 200


def action_and_context(db):
    current=active_notice(db)
    assert current
    action=NoticeResolution(tool="resolve_with_official_notice",notice_ids=[current["notice_id"]],
                            resolution_text="Draft text from model",citizen_next_steps=["Use approved guidance"])
    return action,{"official_notices":[{"notice_id":str(current["notice_id"]),"revision":current["revision"]}]}


def test_research_uses_provider_citations_and_falls_back(monkeypatch):
    from gemini import GeminiError, Usage
    from research import research

    index = "https://nanded.gov.in/en/notice_category/announcements/"
    evidence = "https://nanded.gov.in/en/notice/schedule/"
    calls = []

    def generate(prompt, schema, *, model):
        calls.append(model)
        assert index in prompt and evidence not in prompt
        if model == "gemini-3.8-flash":
            raise GeminiError("Gemini returned HTTP 503")
        result = schema.model_validate({"notices": [
            {"source_url":url,"source_excerpt":"Published schedule",
             "summary":{"title":"Public schedule","is_citizen_relevant":True,"confidence":.95}}
            for url in (evidence, "https://nanded.gov.in/en/notice/unsupported/")
        ]})
        return result, Usage(model,10,20), {evidence}

    monkeypatch.setattr("research.generate",generate)
    results,usage=research({"index_url":index,"allowed_hosts":["nanded.gov.in"],"issuer":"Nanded"}, {})
    assert calls == ["gemini-3.8-flash","gemini-3.6-flash"]
    assert usage.model == calls[-1]
    assert [item.source_url for item in results] == [evidence]


def test_direct_research_does_not_send_hive_credentials_to_deepseek(monkeypatch):
    from research import research
    from gemini import GeminiError

    monkeypatch.setenv("NIVARAN_NOTICE_PROVIDER", "deepseek")
    monkeypatch.delenv("NIVARAN_NOTICE_DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://api-cdn.thehive.ai/api/v3")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-hive-key")
    monkeypatch.setattr("httpx.post", lambda *_args, **_kwargs: pytest.fail("Hive key must stay on Hive"))
    with pytest.raises(GeminiError, match="direct DeepSeek API key is required"):
        research({"index_url":"https://nanded.gov.in/en/notice_category/announcements/",
                  "allowed_hosts":["nanded.gov.in"],"issuer":"Nanded"}, {})


def test_fixture_documents_noise_scanned_and_idempotent(db, monkeypatch):
    fixtures=list(fixture_documents(datetime.now(IST).date()))
    assert {document.key for document,_ in fixtures} == {"rationing","rto-warning","ration-ekyc","tender","scanned"}
    rows=db.execute("""SELECT item_key,status,auto_resolve_eligible FROM official_dept_notices
                       WHERE source_id=%s ORDER BY revision DESC""",(FIXTURE_ID,)).fetchall()
    states={row["item_key"]:row["status"] for row in reversed(rows)}
    assert states=={"rationing":"ACTIVE","rto-warning":"ACTIVE","ration-ekyc":"ACTIVE",
                    "tender":"IGNORED","scanned":"NEEDS_MANUAL_SUMMARY"}
    assert not next(row for row in rows if row["item_key"]=="rto-warning")["auto_resolve_eligible"]
    run=db.execute("INSERT INTO notice_sync_runs(trigger,requested_by) VALUES ('FIXTURE','pytest') RETURNING *").fetchone()
    result=execute_run(db,run,fixture_mode=True)
    assert result["counts"]=={"unchanged":5}


def test_unreachable_source_keeps_valid_records(db):
    db.execute("UPDATE department_notice_sources SET enabled=true WHERE source_id='nwcmc'")
    run=db.execute("INSERT INTO notice_sync_runs(trigger,requested_by) VALUES ('MANUAL','pytest') RETURNING *").fetchone()
    original=active_notice(db)
    def unavailable(_source, _catalog):
        raise TimeoutError("synthetic timeout")
    result=execute_run(db,{**run,"requested_source_id":"nwcmc"},discover=unavailable)
    assert result["status"]=="SYNC_DEGRADED"
    assert result["sources"]==[{"source_id":"nwcmc","status":"SYNC_DEGRADED","error":"TimeoutError"}]
    assert active_notice(db)["notice_id"]==original["notice_id"]


def test_expiry_and_revocation_rejected_at_execution(db):
    for expression in ("status='REVOKED'", "valid_until=now()-interval '1 second'"):
        action,context=action_and_context(db)
        gid,_,incident=case(db)
        with pytest.raises(RuntimeError,match="rollback test fixture"):
            with db.transaction():
                db.execute("UPDATE official_dept_notices SET "+expression+" WHERE notice_id=%s",(action.notice_ids[0],))
                assert resolve_notice(db,incident,action,.99,context)=="NOTICE_EVIDENCE_UNAVAILABLE"
                assert db.execute("SELECT count(*) AS n FROM official_notice_resolutions WHERE grievance_id=%s",(gid,)).fetchone()["n"]==0
                raise RuntimeError("rollback test fixture")


def test_lookup_cache_ttl_disable_and_failure(db, monkeypatch):
    clock=[300.]
    monkeypatch.setattr(notice_read,"monotonic",lambda:clock[0])
    rows=notice_read.read_official_notices("D002","C004","T015")
    assert len(rows)==1 and rows[0]["notice_type"]=="SCHEDULE_ROUTINE"
    assert notice_read.read_official_notices("D002","C004","T010")==[]
    real_connect=notice_read.connect
    def unavailable():
        raise ConnectionError("offline fixture")
    monkeypatch.setattr(notice_read,"connect",unavailable)
    assert notice_read.read_official_notices("D002","C004","T015")==rows
    clock[0]+=notice_read.TTL_SECONDS+1
    assert notice_read.read_official_notices("D002","C004","T015")==[]
    monkeypatch.setattr(notice_read,"connect",real_connect)
    db.execute("UPDATE department_notice_sources SET enabled=false WHERE source_id=%s",(FIXTURE_ID,))
    db.commit()
    try:
        assert notice_read.read_official_notices("D002","C004","T015")==[]
    finally:
        db.execute("UPDATE department_notice_sources SET enabled=true WHERE source_id=%s",(FIXTURE_ID,))
        db.commit()


def test_lookup_warm_latency(db):
    from services.tools.notice_read import _NOTICE_SQL

    assert notice_read.read_official_notices("D002","C004","T015")
    readings=[]
    for _ in range(1000):
        start=perf_counter()
        assert len(notice_read.read_official_notices("D002","C004","T015"))==1
        readings.append((perf_counter()-start)*1000)
    warm_p95=sorted(readings)[949]
    print(f"Cached notice lookup p95: {warm_p95:.4f} ms (1000 samples)")
    assert warm_p95<5
    sql=[]
    for _ in range(100):
        start=perf_counter()
        assert db.execute(_NOTICE_SQL,("D002","T015","",False,"T015")).fetchone()
        sql.append((perf_counter()-start)*1000)
    print(f"Planner warm indexed SQL p95: {sorted(sql)[94]:.4f} ms (100 samples)")


@pytest.mark.parametrize(("category","department","text"),[
    ("C004","D002","When is the schedule? An officer demanded a bribe."),
    ("C010","D005","When is the schedule?"),
    ("C017","D017","When is the schedule?"),
    ("C018","D018","When is the schedule?"),
    ("C026","D016","When is the schedule?"),
    ("C030","D004","When is the schedule?"),
    ("C004","D016","When is the schedule?"),
    ("C004","D017","When is the schedule?"),
    ("C004","D018","When is the schedule?"),
    ("C004","D019","When is the schedule?"),
])
def test_guard_blocks_misconduct_and_protected_cases(db,category,department,text):
    action,context=action_and_context(db)
    gid,_,incident=case(db,category,department,text=text)
    assert resolve_notice(db,incident,action,.99,context)=="NOTICE_REQUIRES_HUMAN_REVIEW"
    status=db.execute("SELECT status,routing_lane FROM grievances WHERE grievance_id=%s",(gid,)).fetchone()
    assert status=={"status":"IN_REVIEW","routing_lane":"HUMAN_QUEUE"}


def test_pipe_burst_during_rationing_dispatches_water_department(db):
    action,context=action_and_context(db)
    _,_,incident=case(db,"C003",text="The local pipeline burst during water rationing. When will someone repair it?")
    assert resolve_notice(db,incident,action,.99,context)=="PHYSICAL_WATER_DISPATCHED"
    assert db.execute("SELECT department_id,status FROM incident_work_orders WHERE incident_id=%s",
                      (incident["incident_id"],)).fetchone()=={"department_id":"D002","status":"ASSIGNED"}


def test_continuing_outage_is_not_treated_as_an_information_request(db):
    action,context=action_and_context(db)
    _,_,incident=case(db,text="When is service back? The supply has been down for five days.")
    assert resolve_notice(db,incident,action,.99,context)=="NOTICE_PHYSICAL_WORK_REQUIRED"


def test_conflicting_notices_fail_closed(db):
    action,context=action_and_context(db)
    row=active_notice(db)
    db.execute("""INSERT INTO official_dept_notices(source_id,item_key,revision,run_id,content_sha256,
                  source_url,title,notice_type,summary_en,citizen_next_steps,department_ids,category_ids,taluka_scope,
                  effective_from,valid_until,status,auto_resolve_eligible)
                  SELECT source_id,'contradictory-test',1,run_id,repeat('x',64),source_url,title,notice_type,
                  'The distribution time is different.',citizen_next_steps,department_ids,category_ids,taluka_scope,
                  effective_from,valid_until,'ACTIVE',true FROM official_dept_notices WHERE notice_id=%s""",(row["notice_id"],))
    _,_,incident=case(db)
    assert resolve_notice(db,incident,action,.99,context)=="NOTICE_EVIDENCE_CONFLICT"


def test_readback_mismatch_rolls_back_resolution_and_outbox(db,monkeypatch):
    from services.tools import incident_actions
    original=incident_actions.close
    action,context=action_and_context(db)
    gid,_,incident=case(db)
    def bad_readback(conn, record, note, *, verify):
        def corrupt_test_row():
            conn.execute("UPDATE official_notice_resolutions SET citations='[]' WHERE grievance_id=%s",(gid,))
            verify()
        return original(conn,record,note,verify=corrupt_test_row)
    monkeypatch.setattr(incident_actions,"close",bad_readback)
    with pytest.raises(ValueError,match="read-back failed"), db.transaction():
        resolve_notice(db,incident,action,.99,context)
    assert db.execute("SELECT status FROM grievances WHERE grievance_id=%s",(gid,)).fetchone()["status"]=="IN_REVIEW"
    assert not db.execute("SELECT 1 FROM official_notice_resolutions WHERE grievance_id=%s",(gid,)).fetchone()
    assert not db.execute("SELECT 1 FROM outbox_events WHERE aggregate_id=%s AND event_type='CITIZEN_NOTIFY'",(gid,)).fetchone()


@pytest.mark.parametrize("decision",["CONFIRM","DISPUTE"])
def test_real_worker_citation_and_citizen_feedback(db,api,monkeypatch,decision):
    from nivaran_contracts.messaging import GrievanceSubmittedEvent, GrievanceSubmittedPayload
    from services.tools.policy import route
    monkeypatch.syspath_prepend(str(ROOT/"services/enrichment-worker"))
    monkeypatch.setenv("NIVARAN_AGENT_WORKFLOW","1")
    monkeypatch.setenv("EMBEDDING_REQUIRE_NEURAL","0")
    from enrichment_pipeline import EnrichmentPipeline

    action,context = action_and_context(db)
    site=f"Synthetic kiosk {uuid4().hex[:8]} at Nanded market"
    candidate=active_notice(db)
    if decision=="CONFIRM":
        db.execute("""INSERT INTO department_notice_sources
                      (source_id,issuer,allowed_hosts,department_ids,taluka_ids,enabled,allow_auto_resolution,source_kind)
                      VALUES ('department-portal-test','Synthetic Water Supply',ARRAY['nanded.gov.in'],
                              ARRAY['D002'],ARRAY['T015'],true,true,'OFFICIAL') ON CONFLICT DO NOTHING""")
        db.commit()
        def login(username):
            response=api.post("/api/officer/login",json={"username":username,"password":"nivaran_officer_dev_only"})
            assert response.status_code==200,response.text
            return {"Authorization":"Bearer "+response.json()["token"]}

        department_header = login("officer.d002")
        day=datetime.now(IST).date().isoformat()
        payload={
            "source_url":"https://nanded.gov.in/en/notice/synthetic-water-"+site.split()[2]+"/",
            "match_terms":[site.rsplit(" at ",1)[0]],
            "summary":{"is_citizen_relevant":True,"confidence":1,"notice_type":"SCHEDULE_ROUTINE",
                       "title":"Synthetic water distribution hours",
                       "department_ids":["D002"],"category_ids":["C004"],"taluka_scope":["T015"],
                       "effective_from":day,"valid_until":day,"summary_en":candidate["summary_en"],
                       "citizen_next_steps":candidate["citizen_next_steps"]},
        }
        base="/api/officer/official-notices"
        def upload():
            return api.post(base+"/department/upload",headers=department_header,data={"notice":json.dumps(payload)},
                            files={"file":("synthetic-water-circular.txt","Synthetic water hours fixture","text/plain")})

        created=upload()
        assert created.status_code==201,created.text
        new_id=created.json()["notice_id"]
        assert created.json()["status"]=="ACTIVE" and created.json()["auto_resolve_eligible"]
        assert upload().json()["notice_id"]==new_id
        matching=lambda question: [row["notice_id"] for row in
            notice_read.read_official_notices("D002","C004","T015",question,fresh=True)]
        assert new_id in matching(site)
        assert new_id not in matching("What are the water hours at a different standpipe?")
        candidate=db.execute("SELECT * FROM official_dept_notices WHERE notice_id=%s",(new_id,)).fetchone()
        assert candidate["reviewed_by"] == "officer.d002"
        assert candidate["review_note"] == "Published by owning department"
        action=action.model_copy(update={"notice_ids":[candidate["notice_id"]]})
        context={"official_notices":[{"notice_id":new_id,"revision":candidate["revision"]}]}
    question=f"The citizen is asking for the published water supply distribution hours at {site}, Nanded taluka."
    if decision=="CONFIRM":
        start=api.post("/api/intake/session/start",json={
            "channel":"WEB","message_id":str(uuid4()),"text":question,
        })
        assert start.status_code==200,start.text
        draft=start.json()
        draft_path=f"/api/intake/session/{draft['draft_id']}"
        headers={"Authorization":"Bearer "+draft["stream_token"]}
        edited=api.patch(draft_path+"/edit",headers=headers,json={
            "category_id":"C004","broad_location_taluka":"Nanded","address":site,"nearby_landmark":site,"scrubbed_summary":question,
        })
        assert edited.status_code==200,edited.text
        if edited.json()["status"] != "AWAITING_CONFIRM":
            # Current intake explicitly offers optional photos before final review.
            skipped=api.post(draft_path+"/attachments/skip",headers=headers)
            assert skipped.status_code==200,skipped.text
            assert skipped.json()["status"]=="AWAITING_CONFIRM", {k:skipped.json().get(k) for k in ("status","intent","missing_required_fields","questions")}
        filed=api.post(draft_path+"/confirm",headers=headers)
        assert filed.status_code==200,filed.text
        gid,receipt=filed.json()["grievance_id"],filed.json()["receipt_token"]
        draft_id=draft["draft_id"]
    else:
        gid,receipt,incident=case(db,text=question)
        db.execute("UPDATE grievances SET broad_location_taluka='Nanded',address=%s WHERE grievance_id=%s",(site,gid))
        draft_id=f"draft-{gid}"
    submitted=GrievanceSubmittedEvent(payload=GrievanceSubmittedPayload(
        grievance_id=gid,draft_id=draft_id,category_id="C004",department_id="D002",broad_location_taluka="Nanded",
    ))
    class IsolatedEmbedding:
        model = "notice-fixture-vector"

        def embed(self, text):
            # Keep this E2E independent of older synthetic incidents left by previous runs.
            rng = Random(text)
            return [rng.choice((-1.0,1.0)) for _ in range(1536)]

    EnrichmentPipeline(embedding_provider=IsolatedEmbedding()).process_event(db,submitted,message_id=f"notice-enrich:{gid}")
    incident=db.execute("""SELECT i.* FROM incidents i JOIN grievances g USING(incident_id)
                           WHERE g.grievance_id=%s FOR UPDATE OF i""",(gid,)).fetchone()
    assert "official_notices" not in incident["enrichment_snapshot"]
    assert route(db,incident)
    db.commit()
    spec=importlib.util.spec_from_file_location("notice_test_planner",ROOT/"services/planner-worker/worker.py")
    worker=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    original_claim=worker.claim
    monkeypatch.setattr(worker,"claim",lambda conn,event_type:original_claim(conn,event_type,aggregate_id=str(incident["incident_id"])))
    fixture=dict(plan_summary="Cite the published schedule.",confidence=.99,reason_code="NOTICE_CANDIDATE",
                 tool_calls=[action.model_dump(mode="json")],verification_brief=None)
    assert worker.run_once(fixture=fixture)
    assert not worker.run_once(fixture=fixture)
    db.commit()
    fresh=db.execute("SELECT * FROM incidents WHERE incident_id=%s",(incident["incident_id"],)).fetchone()
    assert resolve_notice(db,fresh,action,.99,context)=="ALREADY_PROCESSED"
    assert db.execute("""SELECT count(*) AS n FROM outbox_events WHERE aggregate_id=%s AND event_type='CITIZEN_NOTIFY'""",
                      (gid,)).fetchone()["n"]==1
    db.commit()
    public=api.get(f"/api/grievances/{gid}")
    assert public.status_code==200 and public.json()["official_notices"]==[]
    assert api.get(f"/api/public/ai-logs/{gid}").status_code==404
    path=f"/api/grievances/{gid}"
    private=api.post(path+"/private-status",json={"receipt_token":receipt})
    assert private.status_code==200,private.text
    record=private.json()
    assert record["status"]=="RESOLVED_PENDING_ACK"
    citation=record["official_notices"][0]
    assert citation["notice_id"]==str(candidate["notice_id"])
    assert citation["summary_en"]==candidate["summary_en"] and citation["source_url"]==candidate["source_url"]
    assert "Draft text from model" not in record["resolution_text"]
    if decision=="CONFIRM":
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from routers.public_ai_logs import router

        monkeypatch.setenv("NIVARAN_PUBLIC_DEMO_CASE_IDS",gid)
        app=FastAPI()
        app.include_router(router)
        with TestClient(app) as signed_out:
            published=signed_out.get(f"/api/public/ai-logs/{gid}")
        assert published.status_code==200,published.text
        assert published.json()["official_notices"]==[citation]
    response=api.post(path+"/feedback",json={"receipt_token":receipt,"decision":decision,"note":"Synthetic QA feedback"})
    assert response.status_code==200,response.text
    state=db.execute("SELECT status,routing_lane FROM grievances WHERE grievance_id=%s",(gid,)).fetchone()
    assert state["status"]==("CLOSED" if decision=="CONFIRM" else "DISPUTED")
    print(f"{gid}: citizen {decision}, final status {state['status']}")
    if decision=="DISPUTE":
        assert state["routing_lane"]=="HUMAN_QUEUE"
        assert api.post(path+"/private-status",json={"receipt_token":receipt}).json()["official_notices"]==[]


def test_officer_async_sync_upload_review_and_role(db,api):
    def login(name):
        response=api.post("/api/officer/login",json={"username":name,"password":"nivaran_officer_dev_only"})
        assert response.status_code==200,response.text
        return {"Authorization":"Bearer "+response.json()["token"]}
    addressal=login("resolver")
    department=login("officer.d002")
    route="/api/officer/official-notices"
    assert api.post(route+"/sync",headers=department).status_code==403
    sync=api.post(route+"/sync",headers=addressal)
    assert sync.status_code==202,sync.text
    sync_id=sync.json()["run_id"]
    assert api.post(route+"/sync",headers=addressal).json()["run_id"]==sync_id
    done=run_once(fixture_mode=True)
    assert done["run_id"]==sync_id and done["counts"]["unchanged"]==5
    attachment=api.post(route+"/uploads",headers=addressal,data={"title":"Synthetic officer circular"},
                        files={"file":("circular.txt",f"Local training notice {uuid4()}","text/plain")})
    assert attachment.status_code==202,attachment.text
    run_id=attachment.json()["run_id"]
    assert run_once(fixture_mode=True)["run_id"]==run_id
    assert api.get(route+f"/runs/{run_id}/upload",headers=addressal).status_code==200
    listed=api.get(route,headers=addressal).json()["notices"]
    notice=next(row for row in listed if row["run_id"]==run_id)
    assert notice["status"]=="NEEDS_MANUAL_SUMMARY"
    summary=dict(next(data for document,data in fixture_documents(datetime.now(IST).date()) if document.key=="rationing"))
    reviewed=api.post(route+f"/{notice['notice_id']}/review",headers=addressal,json={
        "decision":"APPROVE","reason":"Synthetic scope checked","summary":summary,
    })
    assert reviewed.status_code==200,reviewed.text
    row=db.execute("SELECT source_url,auto_resolve_eligible,status FROM official_dept_notices WHERE notice_id=%s",
                   (notice["notice_id"],)).fetchone()
    assert row=={"source_url":None,"auto_resolve_eligible":False,"status":"ACTIVE"}
    assert api.post(route+f"/{notice['notice_id']}/review",headers=addressal,json={
        "decision":"REVOKE","reason":"End of synthetic test",
    }).status_code==200
    declined=api.post(route+"/uploads",headers=addressal,data={"title":"Synthetic draft to reject"},
                      files={"file":("draft.txt",f"Unverified draft {uuid4()}","text/plain")})
    assert declined.status_code==202
    declined_run=declined.json()["run_id"]
    assert run_once(fixture_mode=True)["run_id"]==declined_run
    decline_notice=next(item for item in api.get(route,headers=addressal).json()["notices"]
                        if item["run_id"]==declined_run)
    assert api.post(route+f"/{decline_notice['notice_id']}/review",headers=addressal,json={
        "decision":"REJECT","reason":"Synthetic circular lacks verified authority",
    }).json()["status"]=="REJECTED"


def test_deployment_target_requires_matching_database_and_public_schema(monkeypatch):
    from contextlib import contextmanager

    queries = []
    class Database:
        def execute(self, query):
            queries.append(query)
            return self
        def fetchone(self):
            return ("notice_deployment_test", "public")
    @contextmanager
    def database():
        yield Database()
    monkeypatch.setenv("DATABASE_URL", "postgresql://test@db.internal/notice_deployment_test")
    monkeypatch.setenv("NIVARAN_NOTICE_TARGET_DATABASE", "notice_deployment_test")
    monkeypatch.setenv("NIVARAN_OFFICIAL_NOTICES", "1")
    monkeypatch.setattr(_worker, "connect", database)
    _worker.require_deployment()
    assert queries == ["SELECT current_database(), current_schema()"]


@pytest.mark.parametrize("dsn,target,enabled", [
    ("postgresql://test@db.internal/app", "", "1"),
    ("postgresql://test@db.internal/app", "app", "0"),
    ("postgresql://test@db.internal/wrong", "app", "1"),
    ("postgresql://test@db.internal/nivaran_notice_staging", "nivaran_notice_staging", "1"),
    ("postgresql://test@db.internal/postgres", "postgres", "1"),
    ("dbname=app", "app", "1"),
    ("not a database URL with private values", "app", "1"),
])
def test_deployment_guard_rejects_implicit_or_wrong_target(monkeypatch, dsn, target, enabled):
    monkeypatch.setenv("DATABASE_URL", dsn)
    monkeypatch.setenv("NIVARAN_NOTICE_TARGET_DATABASE", target)
    monkeypatch.setenv("NIVARAN_OFFICIAL_NOTICES", enabled)
    def unexpected():
        raise AssertionError("Rejected configuration must not connect")
    monkeypatch.setattr(_worker, "connect", unexpected)
    with pytest.raises(SystemExit) as failure:
        _worker.require_deployment()
    assert "private values" not in str(failure.value)


@pytest.mark.parametrize("identity", [("other", "public"), ("app", "fixture_schema")])
def test_deployment_guard_checks_actual_server_identity(monkeypatch, identity):
    from contextlib import contextmanager

    class Database:
        def execute(self, query):
            return self
        def fetchone(self):
            return identity
    @contextmanager
    def database():
        yield Database()
    monkeypatch.setenv("DATABASE_URL", "postgresql://test@db.internal/app")
    monkeypatch.setenv("NIVARAN_NOTICE_TARGET_DATABASE", "app")
    monkeypatch.setenv("NIVARAN_OFFICIAL_NOTICES", "1")
    monkeypatch.setattr(_worker, "connect", database)
    with pytest.raises(SystemExit, match="wrong database or schema"):
        _worker.require_deployment()


@pytest.mark.parametrize("options", [
    {"fixture_mode": True, "deployment": True},
    {"fixture_mode": True, "staging": True},
    {"staging": True, "deployment": True},
])
def test_remote_collector_never_runs_fixture_mode(options):
    with pytest.raises(SystemExit):
        _worker.require_target(**options)


def test_deployed_collector_rejects_queued_fixture_without_processing():
    class Database:
        def __init__(self):
            self.calls = []
        def execute(self, query, parameters):
            self.calls.append((query, parameters))
    database = Database()
    result = execute_run(database, {"trigger": "FIXTURE", "run_id": "synthetic-run"}, allow_fixture_runs=False)
    assert result["status"] == "SYNC_DEGRADED"
    assert result["error"] == "FIXTURES_DISABLED"
    assert len(database.calls) == 1
    assert "UPDATE notice_sync_runs" in database.calls[0][0]


def test_upload_does_not_fan_out_to_other_enabled_sources(db):
    db.execute("""INSERT INTO department_notice_sources(source_id,issuer,department_ids,source_kind,enabled)
                  VALUES ('other-upload-test','Synthetic second source',ARRAY['D001'],'UPLOAD',true)""")
    run = db.execute("""INSERT INTO notice_sync_runs(trigger,requested_by,upload_title,upload_body)
                        VALUES ('UPLOAD','synthetic-test','One central circular',%s) RETURNING *""",
                     (f"Isolated manual circular {uuid4()}".encode(),)).fetchone()
    result = execute_run(db, run, allow_fixture_runs=False)
    assert result["status"] == "COMPLETE"
    rows = db.execute("SELECT source_id,status FROM official_dept_notices WHERE run_id=%s", (run["run_id"],)).fetchall()
    assert rows == [{"source_id": "officer-upload", "status": "NEEDS_MANUAL_SUMMARY"}]
