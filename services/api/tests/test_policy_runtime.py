"""Full-schema, isolated PostgreSQL tests for live snapshot application."""
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from nivaran_catalog import live_policy
from nivaran_catalog.policy_snapshots import CONFIG_FILES, validate_snapshot
from nivaran_db import policy_store
from services.tools.policy_runtime import apply_active, update_answers

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / 'packages/catalog/tests/fixtures/policy_updates'


@pytest.fixture
def runtime(monkeypatch):
    dsn = os.getenv('NIVARAN_POLICY_TEST_DSN')
    if not dsn:
        pytest.skip('Set isolated NIVARAN_POLICY_TEST_DSN')
    info = conninfo_to_dict(dsn)
    assert info['host'] in {'127.0.0.1','localhost','::1'} and info['dbname'] == 'nivaran_policy_test'
    schema = 'runtime_test_' + uuid4().hex
    with psycopg.connect(dsn,autocommit=True) as db:
        for extension in ('vector','pg_trgm'):
            db.execute(sql.SQL('CREATE EXTENSION IF NOT EXISTS {} WITH SCHEMA public').format(sql.Identifier(extension)))
        db.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    target = make_conninfo(dsn, options=f'-c search_path={schema},public')
    def connect():
        return psycopg.connect(target,row_factory=dict_row)
    try:
        with connect() as db:
            for file in sorted((ROOT/'packages/seed-data/sql').glob('*.sql')):
                if not file.name.startswith('99-'):
                    db.execute(file.read_text())
        monkeypatch.setenv('DATABASE_URL',target)
        monkeypatch.setenv('NIVARAN_POLICY_RUNTIME','1')
        yield connect
    finally:
        live_policy._compile.cache_clear()
        with psycopg.connect(dsn,autocommit=True) as db:
            db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


def activate(db, version, previous):
    validation = validate_snapshot(version,{name:(FIXTURES/version/name).read_bytes() for name in CONFIG_FILES})
    staged = policy_store.stage_snapshot(db,validation,'test-operator')
    policy_store.activate_snapshot(db,version,staged['checksum'],previous,'test-operator')
    return apply_active(db)


def insert_case(db, category='C001', *, historical=False, status='IN_REVIEW', answers=None):
    gid = 'GRV-2026-' + str(db.execute('SELECT count(*) n FROM grievances').fetchone()['n']+1).zfill(6)
    engine = live_policy.current(db)
    row = dict(grievance_id=gid,category_id=category,responsible_department_id='D001',broad_location_taluka='Nanded',
               submitted_at=datetime(2026,12,1,tzinfo=timezone.utc),status=status,ext_metadata={'policy_answers':answers or {}},
               sensitive=False,identity_hiding=False,privacy_mode='ANONYMOUS')
    decision = live_policy.assess(engine,row)
    row['ext_metadata'].update(policy_version=engine.version,policy_decision=decision.model_dump(mode='json'))
    db.execute('''INSERT INTO grievances(grievance_id,category_id,responsible_department_id,broad_location_taluka,
                  submitted_at,status,ext_metadata,is_historical,sla_due_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
               (gid,category,decision.department_id,'Nanded',row['submitted_at'],status,Jsonb(row['ext_metadata']),historical,decision.sla_due_at))
    return gid


def test_activation_projects_all_versions_and_idempotently_completes_job(runtime):
    with runtime() as db:
        for version, previous, count in [('V2',None,40),('V3','V2',50),('V4','V3',60)]:
            result = activate(db,version,previous)
            assert result['processed'] == 0
            assert live_policy.current(db).version == version
            assert db.execute('SELECT count(*) n FROM category_master').fetchone()['n'] == count
            assert policy_store.current_policy(db)['application_status'] == 'COMPLETE'
            assert apply_active(db)['already_applied'] is True


def test_open_case_keeps_reference_date_and_history_and_accepts_followup(runtime):
    with runtime() as db:
        activate(db,'V2',None)
        gid = insert_case(db,answers={'landmark':'Town hall'})
        old = db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
        activate(db,'V3','V2')
        new = db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
        assert new['submitted_at'] == old['submitted_at']
        assert new['sla_due_at'] != old['sla_due_at']
        assert new['routing_lane'] == 'HUMAN_QUEUE'
        assert new['ext_metadata']['policy_decision']['missing_fields'] == ['access_blocked']
        result = update_answers(db,gid,{'access_blocked':False})
        assert result.answers_complete
        assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n'] == 1
        assert db.execute('SELECT count(*) n FROM policy_case_decisions').fetchone()['n'] == 1
        assert db.execute("SELECT count(*) n FROM outbox_events WHERE idempotency_key LIKE 'policy-answers:%'").fetchone()['n'] == 1
        update_answers(db,gid,{'access_blocked':False})
        assert db.execute("SELECT count(*) n FROM outbox_events WHERE idempotency_key LIKE 'policy-answers:%'").fetchone()['n'] == 1


def test_failed_application_rolls_back_pointer_catalog_jobs_and_case_changes(runtime,monkeypatch):
    with runtime() as db:
        activate(db,'V2',None)
        gid = insert_case(db)
    import services.tools.policy_runtime as module
    original = module.apply_case
    def fail(db,row,engine):
        original(db,row,engine)
        raise RuntimeError('synthetic failure after case mutation')
    monkeypatch.setattr(module,'apply_case',fail)
    with pytest.raises(RuntimeError), runtime() as db:
        activate(db,'V3','V2')
    with runtime() as db:
        assert live_policy.current(db).version == 'V2'
        assert db.execute('SELECT count(*) n FROM category_master').fetchone()['n'] == 40
        assert db.execute('SELECT count(*) n FROM policy_activations').fetchone()['n'] == 1
        assert db.execute('SELECT count(*) n FROM policy_case_decisions').fetchone()['n'] == 0
        assert db.execute('SELECT ext_metadata FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()['ext_metadata']['policy_version'] == 'V2'


def test_active_pointer_refresh_and_historical_cases_remain_unchanged(runtime):
    with runtime() as db:
        activate(db,'V2',None)
        old_engine = live_policy.current(db)
        gid = insert_case(db,historical=True,status='CLOSED')
        before = db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
        activate(db,'V3','V2')
        assert old_engine.version == 'V2'
        assert live_policy.current(db).version == 'V3'
        assert before == db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()


def test_database_rejects_stale_case_writes(runtime):
    with runtime() as db:
        activate(db,'V2',None)
        gid = insert_case(db)
        activate(db,'V3','V2')
    with pytest.raises(psycopg.errors.SerializationFailure), runtime() as db:
        db.execute("UPDATE grievances SET ext_metadata=jsonb_set(ext_metadata,'{policy_version}','\"V2\"') WHERE grievance_id=%s",(gid,))


def test_activation_fences_inflight_work_and_retains_completed_orders(runtime):
    from uuid import uuid4
    with runtime() as db:
        activate(db,'V2',None)
        gid = insert_case(db,answers={'landmark':'Town hall'})
        iid = uuid4()
        db.execute("""INSERT INTO incidents(incident_id,incident_code,category_id,department_id,taluka_id,
                   status,routing_lane,work_round,workflow_version,sla_deadline) VALUES (%s,'INC-POLICY-TEST','C001','D021','T015','WAITING_ON_DEPT','AI_LANE',1,4,now()+interval '1 day')""",(iid,))
        db.execute('UPDATE grievances SET incident_id=%s WHERE grievance_id=%s',(iid,gid))
        db.execute("""INSERT INTO incident_work_orders(incident_id,department_id,work_round,instructions,status,due_at)
                      VALUES (%s,'D021',1,'Inspect the road','IN_PROGRESS',now()+interval '1 day')""",(iid,))
        activate(db,'V3','V2')
        parent = db.execute('SELECT * FROM incidents WHERE incident_id=%s',(iid,)).fetchone()
        assert parent['work_round'] == 2 and parent['workflow_version'] == 5
        assert parent['routing_lane'] == 'HUMAN_QUEUE' and parent['status'] == 'IN_REVIEW'
        assert db.execute('SELECT status FROM incident_work_orders WHERE incident_id=%s',(iid,)).fetchone()['status'] == 'RETURNED'
        assert db.execute('SELECT routing_reason_code FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()['routing_reason_code'] == 'POLICY_HANDOFF_REQUIRED'


def test_live_catalog_refreshes_without_restart(runtime):
    from nivaran_catalog.provider import CatalogProvider
    from domain.intake_catalog import load_intake_catalog
    with runtime() as db:
        activate(db,'V2',None)
    provider = CatalogProvider(ttl_seconds=999999)
    assert provider.category('C040') and provider.category('C060') is None
    assert len(load_intake_catalog().categories) == 40
    with runtime() as db:
        activate(db,'V3','V2')
        activate(db,'V4','V3')
    assert provider.category('C060')
    assert provider.policy_version == 'V4'
    assert len(load_intake_catalog().categories) == 60


def test_followup_api_requires_owner_or_receipt_and_hides_answers(runtime,monkeypatch):
    from fastapi.testclient import TestClient
    from main import app
    from domain.pg_repository import PostgresRepository
    from domain.draft_service import DraftService
    from domain.publisher import InMemoryPublisher
    from routers import grievances
    with runtime() as db:
        activate(db,'V2',None)
        gid = insert_case(db)
    dsn = os.environ['DATABASE_URL']
    repo = PostgresRepository(dsn)
    service = DraftService(repo,InMemoryPublisher())
    monkeypatch.setattr(grievances,'get_repo',lambda:repo)
    monkeypatch.setattr(grievances,'get_service',lambda:service)
    monkeypatch.setattr(repo,'verify_receipt',lambda g,t:g == gid and t == 'synthetic-private-receipt')
    client = TestClient(app)
    path = f'/api/grievances/{gid}/policy-answers'
    assert client.post(path,json={'policy_answers':{'landmark':'Town hall'}}).status_code == 403
    response = client.post(path,json={'receipt_token':'synthetic-private-receipt','policy_answers':{'landmark':'Town hall'}})
    assert response.status_code == 200,response.text
    assert response.json()['policy_answers'] == {'landmark':'Town hall'}
    assert not client.get(f'/api/grievances/{gid}').json().get('policy_answers')
    invalid = client.post(path,json={'receipt_token':'synthetic-private-receipt','policy_answers':{'not_a_field':'value'}})
    assert invalid.status_code == 422


def test_pg_draft_read_preserves_reviewed_version_and_confirm_rechecks(runtime):
    from domain.pg_repository import PostgresRepository
    from domain.draft_service import DraftService, DraftServiceError
    from domain.records import DraftRecord
    from domain.publisher import InMemoryPublisher
    from nivaran_contracts import DraftStatus
    from nivaran_contracts.schemas import PolicyAnswersRequest
    with runtime() as db:
        activate(db,'V2',None)
    repo = PostgresRepository(os.environ['DATABASE_URL'])
    service = DraftService(repo,InMemoryPublisher())
    draft = repo.create_draft(DraftRecord(draft_id=str(uuid4()),channel='WEB',idempotency_key=str(uuid4()),
        stream_token_hash='a'*64,category_id='C001',responsible_department_id='D021',status=DraftStatus.AWAITING_CONFIRM,
        broad_location_taluka='Loha',nearby_landmark='Municipal school main entrance',address='School entrance',
        created_at=datetime.now(timezone.utc),updated_at=datetime.now(timezone.utc),expires_at=datetime.now(timezone.utc)+timedelta(days=1)))
    assert service.resume(draft).policy_version == 'V2'
    with runtime() as db:
        activate(db,'V3','V2')
    loaded = repo.get_draft(draft.draft_id)
    assert loaded.ext_metadata['policy_version'] == 'V2'
    with pytest.raises(DraftServiceError) as error:
        service.confirm(loaded)
    assert error.value.status_code == 409
    with runtime() as db:
        assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n'] == 0
    updated = service.policy_answers(repo.get_draft(draft.draft_id),PolicyAnswersRequest(policy_answers={'access_blocked':False}))
    assert updated.status == DraftStatus.AWAITING_CONFIRM
    receipt = service.confirm(repo.get_draft(draft.draft_id))
    assert receipt.policy_version == 'V3'
    with runtime() as db:
        assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n'] == 1
        assert db.execute('SELECT token_hash FROM receipt_tokens').fetchone()['token_hash'] != receipt.receipt_token


def test_current_evidence_mode_requires_pairs_and_documented_mode_keeps_dispute_guard():
    from services.tools.proof_policy import requires_proof
    assert not requires_proof({'evidence_mode':'before_after','has_before':False,'disputed_at':None})
    assert requires_proof({'evidence_mode':'officer_note','has_before':True,'disputed_at':None})
    assert requires_proof({'evidence_mode':'officer_note','has_before':False,'disputed_at':datetime.now(timezone.utc)})


def test_confirmation_pointer_lock_blocks_activation_until_commit(runtime):
    from concurrent.futures import ThreadPoolExecutor
    with runtime() as db:
        activate(db,'V2',None)
    with runtime() as reader:
        assert live_policy.current(reader,lock=True).version == 'V2'
        def attempt():
            with runtime() as writer:
                writer.execute("SET LOCAL lock_timeout='100ms'")
                activate(writer,'V3','V2')
        with ThreadPoolExecutor(max_workers=1) as pool:
            with pytest.raises(psycopg.errors.LockNotAvailable):
                pool.submit(attempt).result(timeout=5)
        assert live_policy.current(reader).version == 'V2'
    with runtime() as db:
        activate(db,'V3','V2')
        assert live_policy.current(db).version == 'V3'


def test_database_blocks_ai_completion_with_missing_policy_information(runtime):
    with runtime() as db:
        activate(db,'V2',None)
        gid = insert_case(db)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), runtime() as db:
        db.execute("UPDATE grievances SET status='RESOLVED',resolution_actor='AI_SYSTEM' WHERE grievance_id=%s",(gid,))


def test_historical_read_masks_current_protection_without_rewriting_history(runtime):
    from domain.pg_repository import PostgresRepository
    with runtime() as db:
        activate(db,'V2',None)
        gid = insert_case(db,category='C005',historical=True,status='CLOSED')
        before = db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    repo = PostgresRepository(os.environ['DATABASE_URL'])
    projected = repo.get_grievance(gid)
    assert projected.sensitive and projected.identity_hiding and projected.privacy_mode == 'MASKED_RELAY'
    with runtime() as db:
        assert db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone() == before


def test_api_bootstrap_applies_pending_registry_before_catalog_construction(runtime):
    from main import prepare_live_policy
    with runtime() as db:
        validation = validate_snapshot('V2',{name:(FIXTURES/'V2'/name).read_bytes() for name in CONFIG_FILES})
        staged = policy_store.stage_snapshot(db,validation,'fixture-operator')
        policy_store.activate_snapshot(db,'V2',staged['checksum'],None,'fixture-operator')
    with pytest.raises(live_policy.PolicyRuntimeChanged):
        live_policy.current()
    prepare_live_policy()
    assert live_policy.current().version == 'V2'
    with runtime() as db:
        assert policy_store.current_policy(db)['application_status'] == 'COMPLETE'


def test_prepare_v5_carries_forward_unchanged_files(runtime, monkeypatch):
    from fastapi.testclient import TestClient
    from guards.officer_auth import OfficerPrincipal, issue_token
    from main import app

    monkeypatch.setenv("NIVARAN_POLICY_UPDATES", "1")
    monkeypatch.setenv("OFFICER_JWT_SECRET", "isolated-policy-v5-test-key")
    with runtime() as db:
        for version, previous in (("V2", None), ("V3", "V2"), ("V4", "V3")):
            activate(db, version, previous)
        baseline = policy_store.current_policy(db)["document"]["files"]
    headers = {"Authorization": "Bearer " + issue_token(
        OfficerPrincipal("local", "local", "RESOLVING_OFFICER", None, None, False),
    )}
    original = (FIXTURES / "V4" / "fields.csv").read_bytes()
    replacement = original.replace(b"Nearest public landmark", b"Nearest road landmark", 1)
    assert replacement != original
    client = TestClient(app)
    root = "/api/officer/policies"
    response = client.post(root+"/prepare", headers=headers, data={"expected_active":"V4"},
                           files=[("files", ("fields.csv", replacement, "text/csv"))])
    assert response.is_success, response.text
    assert response.json()["version"] == "V5"
    preview = client.get(root+"/V5/preview", headers=headers)
    assert preview.is_success, preview.text
    assert preview.json()["active_version"] == "V4"
    assert all(not changes for name in CONFIG_FILES if name != "fields.csv"
               for changes in preview.json()["files"][name].values())
    assert len(preview.json()["files"]["fields.csv"]["changed"]) == 1
    all_files = [("files", (name, replacement if name == "fields.csv" else (FIXTURES / "V4" / name).read_bytes(), "text/csv"))
                 for name in CONFIG_FILES]
    complete_upload = client.post(root+"/prepare", headers=headers, data={"expected_active":"V4"}, files=all_files)
    assert complete_upload.is_success, complete_upload.text
    assert complete_upload.json()["checksum"] == response.json()["checksum"]
    with runtime() as db:
        assert policy_store.current_policy(db)["version"] == "V4"
        prepared = policy_store.get_snapshot(db, "V5")["document"]["files"]
        assert all(prepared[name] == baseline[name] for name in CONFIG_FILES if name != "fields.csv")
        assert any(row["prompt"] == "Nearest road landmark" for row in prepared["fields.csv"])
    activate_v5 = client.post(root+"/V5/activate", headers=headers,
                             json={"checksum":response.json()["checksum"],"expected_active_version":"V4"})
    assert activate_v5.is_success, activate_v5.text
    assert client.get(root+"/active", headers=headers).json()["version"] == "V5"
