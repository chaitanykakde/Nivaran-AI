import os
import importlib.util
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.rows import dict_row

from domain.telemetry import safe_audit
from main import app
from routers import incident_desks, officer, public_ai_logs, public_telemetry
from guards.officer_auth import OfficerPrincipal

A, B, LOCKED, PRIVATE = (f"GRV-2026-{number:06}" for number in range(81,85))
INC = "INC-2026-000081"
PII = "Ada Citizen test@example.com 9822001234 23 Private Road 1234-5678-9012"


def test_public_payload_uses_only_reviewed_evidence():
    record = {
        "action": "draft.clarified", "actor": PII, "reason_code": PII,
        "metadata": {"ai_audit": {"model": PII, "reasoning": PII, "confidence": 1.5}},
        "model_meta": {"public_explanation": [PII, "The report needs more information before it can be filed."]},
    }
    event = safe_audit(record, False, [])
    assert event["summary"] == "The report needs more information before it can be filed."
    assert PII not in str(event)
    assert "confidence" not in event
    assert safe_audit(record, True, [])["transition"] is None


def test_public_transfer_excludes_officer_reason():
    event = safe_audit({
        "action": "officer.incident_transfer",
        "actor": "HUMAN_OFFICER",
        "metadata": {"reason": PII, "department_id": "D002"},
        "model_meta": None,
        "reason_code": None,
    }, False, [])
    assert event["stage"] == "PLANNER"
    assert event["actor"] == "HUMAN_OFFICER"
    assert PII not in str(event)


@pytest.fixture
def api(monkeypatch):
    dsn = os.getenv("NIVARAN_TELEMETRY_TEST_DSN")
    if not dsn:
        pytest.skip("requires an isolated PostgreSQL test database")
    schema = "telemetry_test_" + uuid4().hex
    configuration = f"-c search_path={schema}"
    with psycopg.connect(dsn) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        migration = Path(__file__).resolve().parents[3] / "packages/seed-data/sql/98c-evaluator-telemetry.sql"
        with psycopg.connect(dsn,options=configuration) as db:
            db.execute("""
                CREATE TABLE category_master(category_id text PRIMARY KEY,sensitive bool,identity_hiding bool);
                INSERT INTO category_master VALUES ('C003',false,false),('C010',true,true);
                ALTER TABLE category_master ADD COLUMN responsible_department_id text DEFAULT 'D002';
                ALTER TABLE category_master ADD COLUMN auto_resolution_allowed bool NOT NULL DEFAULT true;
                CREATE TABLE talukas(taluka_id text,taluka_name text);
                INSERT INTO talukas VALUES ('T01','Nanded');
                CREATE TABLE incidents(incident_id uuid PRIMARY KEY,incident_code text,status text,
                   sla_deadline timestamptz,is_private_isolated bool,work_round int DEFAULT 1,
                   routing_lane text,ai_taken_over_at timestamptz,resolved_at timestamptz,updated_at timestamptz,
                   workflow_version int DEFAULT 1,joint_work_order bool DEFAULT false);
                CREATE TABLE joint_work_orders(incident_id uuid,status text,updated_at timestamptz);
                CREATE TABLE grievances(grievance_id text PRIMARY KEY,draft_id uuid,incident_id uuid,
                   status text,submitted_at timestamptz DEFAULT now(),updated_at timestamptz DEFAULT now(),
                   context_health text,precedent_ids text[] DEFAULT '{}',category_id text,
                   sensitive bool DEFAULT false,identity_hiding bool DEFAULT false,
                   is_historical bool DEFAULT false,anon_relay_token text,taluka_id text,
                   disputed_at timestamptz,dispute_reason text,responsible_department_id text DEFAULT 'D002',
                   ext_metadata jsonb DEFAULT '{}',dispute_count int DEFAULT 0,routing_lane text,routing_reason_code text,
                   sla_due_at timestamptz,assigned_officer text,priority text,sla_breached bool DEFAULT false,
                   needs_location_triage bool DEFAULT false,solver_path text,human_review bool,
                   resolution_text text,resolution_actor text,resolved_at timestamptz,
                   citizen_feedback text NOT NULL DEFAULT 'NONE');
                CREATE TABLE grievance_attachments(grievance_id text,kind text,id uuid DEFAULT gen_random_uuid(),uploaded_at timestamptz DEFAULT now());
                CREATE TABLE audit_logs(id bigint GENERATED ALWAYS AS IDENTITY,actor text,actor_type text,
                   actor_id text,action text,draft_id uuid,grievance_id text,incident_id uuid,reason_code text,
                   metadata jsonb,model_meta jsonb,created_at timestamptz DEFAULT now());
                CREATE TABLE outbox_events(event_id uuid DEFAULT gen_random_uuid(),event_type text,status text DEFAULT 'PENDING',aggregate_id text,payload jsonb DEFAULT '{}',
                   created_at timestamptz DEFAULT now(),sent_at timestamptz,next_attempt_at timestamptz DEFAULT now(),
                   idempotency_key text UNIQUE,aggregate_type text);
                CREATE TABLE incident_work_orders(id uuid,incident_id uuid,created_at timestamptz DEFAULT now(),is_redacted bool DEFAULT false,
                   department_id text DEFAULT 'D002',taluka_id text,work_round int DEFAULT 1,
                   superseded_by uuid,status text DEFAULT 'ASSIGNED',due_at timestamptz,updated_at timestamptz DEFAULT now(),completion_note text);
                CREATE TABLE sla_alert_log(work_order_id uuid,deadline_version timestamptz,tier text,
                   audience_key text,created_at timestamptz);
            """)
            for _ in range(2):
                db.execute(migration.read_text())
                db.execute(migration.with_name("98d-evaluator-publication.sql").read_text())
            incident = uuid4()
            db.execute("INSERT INTO incidents(incident_id,incident_code,status,sla_deadline,is_private_isolated) VALUES (%s,%s,'IN_REVIEW',now()+interval '5 hours',false)",(incident,INC))
            for case_id,category,parent in [(A,"C003",incident),(B,"C003",incident),(LOCKED,"C010",None),(PRIVATE,"C003",None)]:
                db.execute("""INSERT INTO grievances(grievance_id,draft_id,incident_id,status,category_id,taluka_id)
                              VALUES (%s,gen_random_uuid(),%s,'IN_REVIEW',%s,'T01')""",(case_id,parent,category))
            for case_id,action in [(A,"comp3.routed"),(B,"planner.apply"),(LOCKED,"draft.clarified")]:
                db.execute("""INSERT INTO audit_logs(actor,action,grievance_id,reason_code,metadata)
                              VALUES ('AI_SYSTEM',%s,%s,'ELIGIBLE_AUTO',jsonb_build_object('private',%s::text))""",
                           (action,case_id,PII))
            db.execute("""INSERT INTO outbox_events(event_id,event_type,status,aggregate_id,sent_at)
                          VALUES (gen_random_uuid(),'CITIZEN_EMAIL','SENT',%s,now())""",(A,))
        def connect(**_):
            return psycopg.connect(dsn,options=configuration,row_factory=dict_row)
        monkeypatch.setattr(public_telemetry,"_connect",connect)
        monkeypatch.setattr(public_ai_logs,"_connect",connect)
        monkeypatch.setenv("NIVARAN_PUBLIC_DEMO_CASE_IDS",",".join((A,B,LOCKED)))
        yield TestClient(app),connect
    finally:
        with psycopg.connect(dsn) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_snapshot_switching_replay_cursor_and_privacy(api, monkeypatch):
    client, connect = api
    base = "/api/public/telemetry/"
    recent = client.get(base+"recent").json()
    alias = next(case["id"] for case in recent["cases"] if case["shielded"])
    assert alias.startswith("ANON-")
    for code in (PRIVATE,LOCKED):
        assert client.get(base+code).status_code == 404
    masked = client.get(base+alias).json()
    assert masked["case"]["taluka"] is None and masked["case"]["submitted_at"] is None
    assert LOCKED not in str(masked) and PII not in str(masked)
    assert masked["case"]["status"] == "IN_REVIEW"
    assert all(event["transition"] != "LOCKED" for event in masked["events"])
    logs = client.get("/api/public/ai-logs/" + alias).json()
    assert logs["grievance"]["grievance_code"] == alias
    assert any(item["action"] == "draft.clarified" for item in logs["audit"])
    assert LOCKED not in str(logs) and PII not in str(logs)
    assert client.get("/api/public/ai-logs/" + LOCKED).status_code == 404

    first = client.get(base+A,params={"limit":1}).json()
    rest = client.get(base+A,params={"after":first["next_cursor"]}).json()
    original = first["events"] + rest["events"]
    assert len({event["event_id"] for event in original}) == len(original)
    assert {"PENDING","SENT"} <= {event["dispatch_status"] for event in original}
    other = client.get(base+B).json()
    assert all(event["case_id"] == B for event in other["events"])
    assert not any(event["kind"] == "comp3.routed" for event in other["events"])
    combined = client.get(base+INC).json()
    assert {"planner.apply","comp3.routed"} <= {event["kind"] for event in combined["events"]}
    assert client.get(base+A,params={"after":other["high_water"]}).status_code == 409
    with connect() as db:
        db.execute("""INSERT INTO audit_logs(actor,action,grievance_id)
                      VALUES ('CITIZEN','grievance.feedback.dispute',%s)""",(A,))
    resume = client.get(base+A,params={"after":first["high_water"]}).json()
    assert [event["transition"] for event in resume["events"]] == ["DISPUTE_REOPEN"]
    assert client.get(base+A,params={"after":resume["high_water"]}).json()["events"] == []
    monkeypatch.setenv("NIVARAN_PUBLIC_DEMO_CASE_IDS",B)
    assert client.get(base+A).status_code == 404
    assert client.get(base+INC).status_code == 404


@pytest.mark.asyncio
async def test_sse_resumes_with_last_event_id(api):
    client, connect = api
    before = client.get("/api/public/telemetry/"+A).json()
    with connect() as db:
        db.execute("""INSERT INTO audit_logs(actor,action,grievance_id)
                      VALUES ('CITIZEN','grievance.feedback.dispute',%s)""",(A,))

    class Request:
        headers = {"last-event-id": before["high_water"]}

        async def is_disconnected(self):
            return False

    response = await public_telemetry.stream(Request(), id=A, after="0")
    iterator = response.body_iterator
    assert await anext(iterator) == "retry: 3000\n\n"
    assert (await anext(iterator)).startswith("event: context\n")
    event = await anext(iterator)
    assert "\nevent: telemetry\n" in event and "DISPUTE_REOPEN" in event
    assert before["high_water"] != event.splitlines()[0].removeprefix("id: ")
    assert await anext(iterator) == ": keep-alive\n\n"
    await iterator.aclose()


def test_synthetic_publication_appears_and_revokes_without_restart(api):
    client, connect = api
    base = "/api/public/telemetry/"
    assert client.get(base+PRIVATE).status_code == 404
    with connect() as db:
        db.execute("INSERT INTO telemetry_publications(grievance_id) VALUES (%s)", (PRIVATE,))
        db.execute("UPDATE grievances SET submitted_at=now() WHERE grievance_id=%s", (PRIVATE,))
    assert client.get(base+"recent").json()["cases"][0]["id"] == PRIVATE
    assert client.get(base+PRIVATE).status_code == 200
    with connect() as db:
        db.execute("UPDATE telemetry_publications SET revoked_at=now() WHERE grievance_id=%s", (PRIVATE,))
    assert client.get(base+PRIVATE).status_code == 404
    assert all(row["id"] != PRIVATE for row in client.get(base+"recent").json()["cases"])



def test_replay_includes_policy_handoff_when_router_uses_planner_admission(api):
    client, connect = api
    with connect() as db:
        db.execute("""INSERT INTO outbox_events(event_id,event_type,status,aggregate_id,payload)
                      VALUES (gen_random_uuid(),'ROUTE_READY','SENT',%s,
                        '{"routing":{"lane":"AI_LANE","reason_code":"ELIGIBLE_AUTO"}}'::jsonb)""",(B,))
        db.execute("""INSERT INTO outbox_events(event_id,event_type,status,aggregate_id)
                      SELECT gen_random_uuid(),'INCIDENT_PLANNER_REQUESTED','SENT',incident_id::text
                      FROM grievances WHERE grievance_id=%s""",(B,))
    events = client.get("/api/public/telemetry/"+B).json()["events"]
    routed = [event for event in events if event["stage"] == "POLICY"]
    assert [(e["kind"], e["verdict"], e["policy_rule"]) for e in routed] == [
        ("ROUTE_READY","AI_LANE","ELIGIBLE_AUTO"),
        ("INCIDENT_PLANNER_REQUESTED","AI_LANE","PLANNER_ADMITTED"),
    ]


def test_hackathon_mode_lists_all_filed_statuses_without_publishing_history(api, monkeypatch):
    client, connect = api
    base = "/api/public/telemetry/"
    monkeypatch.setenv("NIVARAN_TELEMETRY_PUBLISH_ALL_TEST_CASES", "1")
    with connect() as db:
        db.execute("UPDATE grievances SET status='CLOSED' WHERE grievance_id=%s", (B,))
        db.execute("UPDATE grievances SET submitted_at=now()+interval '1 second' WHERE grievance_id=%s", (PRIVATE,))
        db.execute("""INSERT INTO grievances(grievance_id,category_id,is_historical,status)
                      VALUES ('GRV-2024-000001','C003',true,'CLOSED')""")
    cases = client.get(base+"recent").json()["cases"]
    assert cases[0]["id"] == PRIVATE
    assert {item["id"]:item["status"] for item in cases if item["id"] in {A,B}} == {A:"IN_REVIEW", B:"CLOSED"}
    alias = next(case["id"] for case in cases if case["shielded"])
    assert alias.startswith("ANON-")
    assert client.get(base+LOCKED).status_code == 404
    assert client.get(base+alias).status_code == 200
    assert client.get(base+"GRV-2024-000001").status_code == 404
    assert client.get(base+PRIVATE).status_code == 200
    with connect() as db:
        db.execute("INSERT INTO telemetry_publications(grievance_id,revoked_at) VALUES (%s,now())", (PRIVATE,))
    assert client.get(base+PRIVATE).status_code == 404
    assert all(item["id"] != PRIVATE for item in client.get(base+"recent").json()["cases"])



def test_evaluator_demo_directory_paginates_without_expanding_public_logs(api, monkeypatch):
    client, _ = api
    base = "/api/public/telemetry/"
    monkeypatch.setenv("NIVARAN_EVALUATOR_ALL_TEST_CASES", "1")
    all_cases = client.get(base + "recent").json()
    assert all_cases["total"] == len(all_cases["cases"]) == 4
    pages = [client.get(base + "recent", params={"limit": 1, "offset": n}).json()
             for n in range(all_cases["total"])]
    assert [page["cases"][0]["id"] for page in pages] == [case["id"] for case in all_cases["cases"]]
    assert client.get(base + PRIVATE).status_code == 200
    assert client.get("/api/public/ai-logs/" + PRIVATE).status_code == 404
    alias = next(case["id"] for case in all_cases["cases"] if case["shielded"])
    replay = client.get(base + alias).json()
    assert replay["events"] and replay["case"]["next_actor"] == "ADDRESSAL"
    assert LOCKED not in str(replay) and PII not in str(replay)
    assert client.get(base + LOCKED).status_code == 404


def test_unmask_switch_opens_protected_cases_only_in_test_mode(api, monkeypatch):
    client, _ = api
    base = "/api/public/telemetry/"
    monkeypatch.setenv("NIVARAN_TELEMETRY_UNMASK_TEST_CASES", "1")
    recent = client.get(base+"recent").json()["cases"]
    alias = next(case["id"] for case in recent if case["shielded"])
    assert client.get(base+LOCKED).status_code == 404

    monkeypatch.setenv("NIVARAN_TELEMETRY_PUBLISH_ALL_TEST_CASES", "1")
    assert client.get(base+LOCKED).status_code == 404
    monkeypatch.setenv("NIVARAN_TELEMETRY_UNMASK_SYNTHETIC_IDS", LOCKED)
    cases = client.get(base+"recent").json()["cases"]
    assert not any(case["shielded"] or case["id"].startswith("ANON-") for case in cases)
    assert client.get(base+alias).status_code == 404
    for code in (LOCKED,):
        opened = client.get(base+code).json()
        assert opened["case"]["status"] == "IN_REVIEW" and opened["case"]["taluka"]
        assert opened["events"] and all(e["transition"] != "LOCKED" for e in opened["events"])
        assert PII not in str(opened)

    monkeypatch.setenv("NIVARAN_TELEMETRY_UNMASK_TEST_CASES", "0")
    assert client.get(base+LOCKED).status_code == 404
    masked = client.get(base+alias).json()
    assert masked["case"]["shielded"] and LOCKED not in str(masked)


def test_work_order_assignment_is_a_replay_stage(api):
    client, connect = api
    with connect() as db:
        db.execute("""INSERT INTO incident_work_orders(id,incident_id)
                      SELECT gen_random_uuid(),incident_id FROM grievances WHERE grievance_id=%s""",(A,))
    events = client.get("/api/public/telemetry/"+A).json()["events"]
    assigned = [event for event in events if event["kind"] == "work_order.assigned"]
    assert len(assigned) == 1
    assert assigned[0]["stage"] == "OPERATIONS"
    assert assigned[0]["transition"] == "WAITING_ON_DEPT"



def test_department_queue_lists_and_searches_visible_grievance_ids(api, monkeypatch):
    _, connect = api
    monkeypatch.setattr(incident_desks,"_connect",connect)
    principal = OfficerPrincipal("fixture","officer.d002","OFFICER","D002",None,False)
    with connect() as db:
        db.execute("""INSERT INTO incident_work_orders(id,incident_id)
                      SELECT gen_random_uuid(),incident_id FROM grievances WHERE grievance_id=%s""",(A,))
    visible = incident_desks.inbox(principal,limit=25,search=A)["orders"]
    assert len(visible) == 1
    assert visible[0]["incident_code"] == INC
    assert set(visible[0]["grievance_ids"]) == {A,B}
    with connect() as db:
        db.execute("UPDATE grievances SET identity_hiding=true WHERE grievance_id=%s",(B,))
    assert incident_desks.inbox(principal,limit=25,search=A)["orders"] == []
    protected = incident_desks.inbox(principal,limit=25,search=INC)["orders"]
    assert protected[0]["grievance_ids"] == []



def test_legacy_queue_only_grants_open_work_order_to_its_department(api, monkeypatch):
    _, connect = api
    monkeypatch.setattr(officer,"_connect",connect)
    water = OfficerPrincipal("water","officer.d002","OFFICER","D002",None,False)
    other = OfficerPrincipal("other","officer.d003","OFFICER","D003",None,False)
    def assigned_cases(include_ai, principal):
        return [row for row in officer.direct_queue(include_ai, principal)["grievances"]
                if row["grievance_id"] in {A, B}]

    with connect() as db:
        db.execute("""UPDATE grievances
                      SET status='WAITING_ON_DEPT',routing_lane='AI_LANE',
                          ext_metadata='{"department_assignment_pending":true}'
                      WHERE grievance_id=ANY(%s)""",([A,B],))
    assert assigned_cases(True,water) == []
    before = officer._change_version(water)
    work_id = uuid4()
    with connect() as db:
        db.execute("""INSERT INTO incident_work_orders(id,incident_id)
                      SELECT %s,incident_id FROM grievances WHERE grievance_id=%s""",(work_id,A))
    assert officer._change_version(water) != before
    visible = assigned_cases(True,water)
    assert {item["grievance_id"] for item in visible} == {A,B}
    assert {item["work_order_id"] for item in visible} == {work_id}
    assert {item["incident_code"] for item in visible} == {INC}
    assert assigned_cases(True,other) == []
    assert assigned_cases(False,water) == []
    with connect() as db:
        db.execute("UPDATE grievances SET identity_hiding=true WHERE grievance_id=%s",(B,))
    assert assigned_cases(True,water) == []
    with connect() as db:
        db.execute("UPDATE grievances SET identity_hiding=false WHERE grievance_id=%s",(B,))
        db.execute("UPDATE incident_work_orders SET status='RETURNED' WHERE id=%s",(work_id,))
    assert assigned_cases(True,water) == []



@pytest.mark.parametrize("sensitive", [False, True])
def test_verified_water_incident_handoff_and_addressal_reopen(api, sensitive):
    from domain import incident_desk

    client, connect = api
    path = Path(__file__).resolve().parents[2] / "judge-worker/worker.py"
    spec = importlib.util.spec_from_file_location("handoff_judge", path)
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    addressal = OfficerPrincipal("central", "resolver", "RESOLVING_OFFICER", None, None, True)
    with connect() as db:
        incident = db.execute("""UPDATE incidents SET status='READY_FOR_CENTRAL_APPROVAL',routing_lane='HUMAN_QUEUE'
                                 WHERE incident_code=%s RETURNING *""",(INC,)).fetchone()
        iid = incident["incident_id"]
        db.execute("""UPDATE grievances SET status='WAITING_ON_DEPT',solver_path='AI',
                      routing_reason_code='PLANNER_ADMITTED',sensitive=%s WHERE incident_id=%s""",(sensitive,iid))
        db.execute("""INSERT INTO incident_work_orders(id,incident_id,status,completion_note)
                      VALUES (gen_random_uuid(),%s,'VERIFIED_PASS','Repaired the water line and checked supply.')""",(iid,))
        assert worker.advance_verified_incident(db, incident, previously_verified=True) is not sensitive
        current = db.execute("SELECT * FROM incidents WHERE incident_id=%s",(iid,)).fetchone()
        notified = db.execute("SELECT count(*) AS n FROM outbox_events WHERE event_type='CITIZEN_NOTIFY'").fetchone()["n"]
        if sensitive:
            assert current["status"] == "READY_FOR_CENTRAL_APPROVAL" and notified == 0
            return
        assert current["status"] == "RESOLVED_PENDING_ACK" and notified == 2
        assert not worker.advance_verified_incident(db, current, previously_verified=True)
        assert db.execute("SELECT status FROM grievances WHERE grievance_id=%s",(A,)).fetchone()["status"] == "RESOLVED_PENDING_ACK"
        db.execute("UPDATE grievances SET status='CLOSED',citizen_feedback='SATISFIED' WHERE incident_id=%s",(iid,))
        current = db.execute("UPDATE incidents SET status='CLOSED' WHERE incident_id=%s RETURNING *",(iid,)).fetchone()
        assert incident_desk.reopen_resolution(db, current, addressal, "Supply stopped again.")["status"] == "REOPENED"
        case = db.execute("SELECT status,citizen_feedback FROM grievances WHERE grievance_id=%s",(A,)).fetchone()
        assert case == {"status":"REOPENED","citizen_feedback":"NONE"}
        event = db.execute("SELECT metadata FROM audit_logs WHERE action='officer.incident_resolution_reopened'").fetchone()
        assert event["metadata"]["reason"] == "Supply stopped again."
    replay = client.get("/api/public/telemetry/"+A).json()
    assert any(event["kind"] == "officer.incident_resolution_reopened" and
               event["transition"] == "DISPUTE_REOPEN" for event in replay["events"])


def test_addressal_direct_resolution_requires_proof_and_records_audit(api, monkeypatch):
    client, connect = api
    addressal = OfficerPrincipal("central", "resolver", "RESOLVING_OFFICER", None, None, True)
    monkeypatch.setenv("NIVARAN_INCIDENT_DESKS", "1")
    monkeypatch.setattr(incident_desks, "_connect", connect)
    monkeypatch.setitem(app.dependency_overrides, incident_desks.require_officer, lambda: addressal)
    with connect() as db:
        db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE' WHERE incident_code=%s", (INC,))
        db.execute("UPDATE grievances SET disputed_at=now() WHERE grievance_id=%s", (A,))

    path = "/api/officer/incidents/" + INC + "/resolve-direct"
    form = {"reason": "Verified the restoration on site.", "completion_note": "Water service has been restored."}
    denied = client.post(path, data=form)
    assert denied.status_code == 409
    assert "fresh after-repair photo" in denied.json()["detail"]
    with connect() as db:
        assert db.execute("SELECT status FROM incidents WHERE incident_code=%s", (INC,)).fetchone()["status"] == "IN_REVIEW"
        db.execute("UPDATE grievances SET disputed_at=NULL WHERE grievance_id=%s", (A,))

    result = client.post(path, data=form)
    assert result.status_code == 200
    assert result.json()["status"] == "RESOLVED_PENDING_ACK"
    assert client.post(path, data=form).status_code == 409
    with connect() as db:
        audit = db.execute("SELECT metadata FROM audit_logs WHERE action='officer.incident_direct_resolution'").fetchone()
        assert audit["metadata"]["reason"] == form["reason"]
        assert db.execute("SELECT count(*) AS n FROM outbox_events WHERE event_type='CITIZEN_NOTIFY'").fetchone()["n"] == 2
    replay = client.get("/api/public/telemetry/" + A).json()
    assert any(event["kind"] == "officer.incident_direct_resolution" for event in replay["events"])
    assert form["reason"] not in str(replay)


def test_grouped_report_exposes_actual_handoff_and_excludes_old_planner_run(api):
    client, connect = api
    with connect() as db:
        db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE' WHERE incident_code=%s", (INC,))
        db.execute("UPDATE grievances SET status='SUBMITTED' WHERE grievance_id=%s", (A,))
        db.execute("""INSERT INTO audit_logs(actor,action,incident_id,created_at)
                       SELECT 'AI_SYSTEM','planner.apply',incident_id,now()-interval '1 day'
                       FROM incidents WHERE incident_code=%s""",(INC,))
        db.execute("""INSERT INTO outbox_events(event_id,event_type,status,aggregate_id,payload)
                      VALUES (gen_random_uuid(),'ROUTE_READY','SENT',%s,
                              '{"routing":{"lane":"AI_LANE","reason_code":"ELIGIBLE_AUTO"}}'::jsonb)""",(A,))
    snapshot = client.get("/api/public/telemetry/" + A).json()
    assert snapshot["case"]["status"] == "IN_REVIEW"
    assert snapshot["case"]["next_actor"] == "ADDRESSAL"
    assert not any(event["kind"] == "planner.apply" for event in snapshot["events"])
    assert any(event["kind"] == "comp3.routed" and event["verdict"] == "HUMAN_QUEUE"
               for event in snapshot["events"])
    with connect() as db:
        db.execute("UPDATE incidents SET routing_lane='AI_LANE' WHERE incident_code=%s", (INC,))
    normal = client.get("/api/public/telemetry/" + B).json()
    assert normal["case"]["next_actor"] == "AGENT_1"


def test_grouped_resolution_keeps_individual_acknowledgement(api):
    client, connect = api
    with connect() as db:
        db.execute("UPDATE incidents SET status='RESOLVED_PENDING_ACK' WHERE incident_code=%s", (INC,))
        db.execute("UPDATE grievances SET status='CLOSED' WHERE grievance_id=%s", (A,))
        db.execute("UPDATE grievances SET status='RESOLVED_PENDING_ACK' WHERE grievance_id=%s", (B,))
    root = "/api/public/telemetry/"
    confirmed = client.get(root + A).json()["case"]
    pending = client.get(root + B).json()["case"]
    assert (confirmed["status"], confirmed["next_actor"]) == ("CLOSED", None)
    assert (pending["status"], pending["next_actor"]) == ("RESOLVED_PENDING_ACK", "CITIZEN")
