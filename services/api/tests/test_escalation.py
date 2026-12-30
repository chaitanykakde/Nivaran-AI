"""Real transactions, simulated clocks, retry delivery and scoped API checks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from threading import Barrier

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from test_policy_runtime import runtime, activate, insert_case
from services.tools import escalation as ladder
from services.tools import escalation_notifications as inbox

T0 = datetime(2026,12,29,3,30,tzinfo=timezone.utc)


@pytest.fixture
def lab(runtime,monkeypatch):
    monkeypatch.setenv('NIVARAN_ESCALATION','1')
    with runtime() as db:
        for version,previous in [('V2',None),('V3','V2'),('V4','V3')]:
            activate(db,version,previous)
    return runtime


def case(db, *, category='C001', status='IN_REVIEW'):
    gid = insert_case(db,category,status=status,answers={'landmark':'School','access_blocked':False,'days_seen':3})
    state = ladder.sync_id(db,gid,now=T0)
    return gid,state


def state(db,gid):
    return db.execute('SELECT * FROM case_escalations WHERE grievance_id=%s',(gid,)).fetchone()


def test_dispute_then_supervisor_then_senior_with_exact_boundaries_and_no_duplicate(lab):
    with lab() as db:
        gid,initial = case(db)
        original = db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
        assert initial['level'] == 'DUTY'
        assert initial['level_started_at'] == original['submitted_at']
        db.execute("UPDATE grievances SET status='DISPUTED',dispute_count=1 WHERE grievance_id=%s",(gid,))
        assert ladder.dispute(db,gid,now=T0)
        assert not ladder.dispute(db,gid,now=T0)
        supervisor = state(db,gid)
        assert supervisor['level']=='SUPERVISOR' and supervisor['level_due_at']==T0+timedelta(hours=12)
        assert ladder.scan(db,now=T0+timedelta(hours=12)-timedelta(microseconds=1)) == 0
        assert ladder.scan(db,now=T0+timedelta(hours=12)) == 1
        senior = state(db,gid)
        assert senior['level']=='SENIOR' and senior['level_due_at']==T0+timedelta(hours=18)
        assert ladder.scan(db,now=T0+timedelta(hours=12)) == 0
        assert ladder.scan(db,now=T0+timedelta(hours=18)) == 1
        assert state(db,gid)['intervention_required']
        assert ladder.scan(db,now=T0+timedelta(days=100)) == 0
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='ADVANCED'").fetchone()['n']==2
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='INTERVENTION_REQUIRED'").fetchone()['n']==1
        assert original == db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
        assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n']==1
        assert inbox.dispatch(db)==4 # initial duty plus two transitions and one top-level alert
        assert inbox.dispatch(db)==0
        assert db.execute('SELECT count(*) n FROM escalation_notifications').fetchone()['n']==8


def test_sla_only_advances_one_level_per_poll_and_uses_actual_handoff_time(lab):
    with lab() as db:
        gid,_ = case(db)
        assert ladder.scan(db,now=T0)==1
        assert state(db,gid)['level']=='SUPERVISOR'
        assert state(db,gid)['level_due_at']==T0+timedelta(hours=12)
        assert ladder.scan(db,now=T0)==0


@pytest.mark.parametrize('version,previous,windows',[('V2',None,(24,12)),('V3','V2',(24,12))])
def test_earlier_defaults_and_final_local_department_owner(runtime,monkeypatch,version,previous,windows):
    monkeypatch.setenv('NIVARAN_ESCALATION','1')
    with runtime() as db:
        activate(db,'V2',None)
        if version=='V3':
            activate(db,'V3','V2')
        gid,_ = case(db)
        db.execute("UPDATE grievances SET broad_location_taluka='Ardhapur' WHERE grievance_id=%s",(gid,))
        from services.tools.policy_runtime import apply_case
        from nivaran_catalog.live_policy import current
        row = db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
        result = apply_case(db,row,current(db))
        assert state(db,gid)['owner_key']==f'demo:{result.department_id}:duty'
        assert (state(db,gid)['supervisor_hours'],state(db,gid)['senior_hours'])==windows


def test_v4_windows_are_category_specific(lab):
    with lab() as db:
        gid,_ = case(db,category='C002')
        ladder.dispute(db,gid,now=T0,trigger='synthetic-dispute:1')
        assert state(db,gid)['level_due_at']==T0+timedelta(hours=48)
        ladder.scan(db,now=T0+timedelta(hours=48))
        assert state(db,gid)['level_due_at']==T0+timedelta(hours=72)


def test_activation_recomputes_window_from_level_start_not_activation_date(runtime,monkeypatch):
    monkeypatch.setenv('NIVARAN_ESCALATION','1')
    with runtime() as db:
        activate(db,'V2',None)
        gid,_=case(db)
        ladder.dispute(db,gid,now=T0)
        assert state(db,gid)['level_due_at']==T0+timedelta(hours=24)
        activate(db,'V3','V2');activate(db,'V4','V3')
        updated=state(db,gid)
        assert updated['level']=='SUPERVISOR' and updated['level_started_at']==T0
        assert updated['level_due_at']==T0+timedelta(hours=12)
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='ADVANCED'").fetchone()['n']==1


def test_terminal_and_pending_ack_timers_pause_without_auto_closure(lab):
    with lab() as db:
        gid,_=case(db,status='RESOLVED_PENDING_ACK')
        assert ladder.scan(db,now=T0)==0
        assert db.execute('SELECT status FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()['status']=='RESOLVED_PENDING_ACK'
        db.execute("UPDATE grievances SET status='CLOSED' WHERE grievance_id=%s",(gid,))
        assert ladder.scan(db,now=T0+timedelta(days=100))==0


def test_failure_rolls_back_owner_history_and_notifications(lab,monkeypatch):
    with lab() as db:
        gid,_=case(db)
    def fail(*args,**kwargs):
        raise RuntimeError('synthetic outbox failure')
    monkeypatch.setattr(ladder,'publish',fail)
    with pytest.raises(RuntimeError),lab() as db:
        ladder.dispute(db,gid,now=T0)
    with lab() as db:
        assert state(db,gid)['level']=='DUTY'
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='ADVANCED'").fetchone()['n']==0
        assert db.execute('SELECT count(*) n FROM outbox_events').fetchone()['n']==1


def test_delivery_retries_are_visible_and_inbox_insert_is_atomic(lab,monkeypatch):
    with lab() as db:
        gid,_=case(db)
    real = inbox.deliver
    def fail(db,job):
        real(db,job)
        raise RuntimeError('synthetic lost delivery transaction')
    monkeypatch.setattr(inbox,'deliver',fail)
    for attempt in range(5):
        with lab() as db:
            db.execute("UPDATE outbox_events SET next_attempt_at=now() WHERE event_type='ESCALATION_NOTIFY'")
            assert inbox.dispatch(db)==0
    with lab() as db:
        assert db.execute('SELECT count(*) n FROM escalation_notifications').fetchone()['n']==0
        event=db.execute('SELECT status,retry_count FROM outbox_events').fetchone()
        assert event == {'status':'FAILED','retry_count':5}
    monkeypatch.setattr(inbox,'deliver',real)
    with lab() as db:
        db.execute("UPDATE outbox_events SET status='PENDING',retry_count=0,next_attempt_at=now()")
        assert inbox.dispatch(db)==1
        assert db.execute('SELECT count(*) n FROM escalation_notifications').fetchone()['n']==2


def test_concurrent_watchdogs_create_one_transition(lab):
    with lab() as db:
        gid,_=case(db)
    barrier=Barrier(2)
    def poll():
        with lab() as db:
            barrier.wait(timeout=5)
            return ladder.scan(db,now=T0)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:poll(),range(2)))
    assert sum(results)==1
    with lab() as db:
        assert state(db,gid)['level']=='SUPERVISOR'
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='ADVANCED'").fetchone()['n']==1


def test_scoped_timeline_notification_and_delivery_api(lab,monkeypatch):
    from guards.officer_auth import OfficerPrincipal,issue_token
    from main import app
    monkeypatch.setenv('OFFICER_JWT_SECRET','synthetic-escalation-test-secret')
    with lab() as db:
        gid,initial=case(db)
        protected,_=case(db,category='C060')
        db.execute('UPDATE grievances SET sensitive=true,identity_hiding=true WHERE grievance_id=%s',(protected,))
        ladder.dispute(db,gid,now=T0)
        inbox.dispatch(db)
    def headers(role='OFFICER',dept=None,taluka=None,sensitive=False):
        return {'Authorization':'Bearer '+issue_token(OfficerPrincipal('synthetic-user','synthetic',role,dept,taluka,sensitive))}
    client=TestClient(app)
    root='/api/officer/escalations'
    assert client.get(root+'/'+gid).status_code==401
    assert client.get(root+'/'+gid,headers=headers(dept='D002')).status_code==403
    assert client.get(root+'/'+gid,headers=headers(dept=initial['department_id'],taluka='wrong')).status_code==403
    assert client.get(root+'/'+gid,headers=headers(dept=initial['department_id'])).status_code==200
    central=headers('RESOLVING_OFFICER')
    assert client.get(root+'/'+protected,headers=central).status_code==200
    result=client.get(root+'/notifications',headers=central)
    assert result.status_code==200,result.text
    assert protected in {item["grievance_id"] for item in result.json()["notifications"]}
    assert client.get(root+"/"+protected,headers=headers("SUPER_ADMIN")).status_code==403
    delivered=client.get(root+'/delivery-status',headers=central)
    assert delivered.status_code==200,delivered.text
    assert all(row['status']=='SENT' for row in delivered.json()['deliveries'])


def test_pg_feedback_integrates_escalation_once_and_retains_same_reference(lab,monkeypatch):
    from domain.pg_repository import PostgresRepository
    from nivaran_contracts import GrievanceStatus
    monkeypatch.setenv('NIVARAN_INCIDENT_DESKS','1')
    with lab() as db:
        gid,_=case(db,status='RESOLVED_PENDING_ACK')
        original=db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    repo=PostgresRepository(os.environ['DATABASE_URL'])
    grievance=repo.get_grievance(gid)
    assert repo.apply_feedback(grievance,GrievanceStatus.DISPUTED,note='The same fault remains')
    assert not repo.apply_feedback(grievance,GrievanceStatus.DISPUTED,note='Retry of the same feedback')
    with lab() as db:
        assert state(db,gid)['level']=='SUPERVISOR'
        ladder.scan(db) # Overdue original service SLA must not consume the next level.
        assert state(db,gid)['level']=='SUPERVISOR'
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='ADVANCED'").fetchone()['n']==1
        assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n']==1
        assert original==db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()


def test_event_history_is_immutable_and_owners_do_not_create_login_authority(lab):
    with lab() as db:
        gid,_=case(db)
        assert db.execute('SELECT count(*) n FROM escalation_owners').fetchone()['n']==84
        assert db.execute('SELECT count(*) n FROM officer_accounts').fetchone()['n']==0
    with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState),lab() as db:
        db.execute('DELETE FROM escalation_events WHERE grievance_id=%s',(gid,))


def test_top_level_separate_later_dispute_does_not_duplicate_intervention(lab):
    with lab() as db:
        gid,_=case(db)
        ladder.dispute(db,gid,trigger='dispute:1',now=T0)
        ladder.dispute(db,gid,trigger='dispute:2',now=T0)
        ladder.dispute(db,gid,trigger='dispute:3',now=T0)
        ladder.dispute(db,gid,trigger='dispute:4',now=T0)
        assert state(db,gid)['intervention_required']
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='INTERVENTION_REQUIRED'").fetchone()['n']==1
        assert db.execute("SELECT count(*) n FROM outbox_events").fetchone()['n']==4


def test_citizen_private_projection_and_public_status_hide_owner_keys(lab,monkeypatch):
    from main import app
    from domain.draft_service import DraftService
    from domain.pg_repository import PostgresRepository
    from domain.publisher import InMemoryPublisher
    from routers import grievances
    with lab() as db:
        gid,_=case(db)
        ladder.dispute(db,gid,now=T0)
        inbox.dispatch(db)
    repo=PostgresRepository(os.environ['DATABASE_URL'])
    service=DraftService(repo,InMemoryPublisher())
    monkeypatch.setattr(grievances,'get_repo',lambda:repo)
    monkeypatch.setattr(grievances,'get_service',lambda:service)
    monkeypatch.setattr(repo,'verify_receipt',lambda g,t:g==gid and t=='synthetic-private-case-receipt')
    client=TestClient(app)
    public=client.get('/api/grievances/'+gid)
    assert public.status_code==200 and not public.json().get('escalation')
    private=client.post('/api/grievances/'+gid+'/private-status',json={'receipt_token':'synthetic-private-case-receipt'})
    assert private.status_code==200,private.text
    summary=private.json()['escalation']
    assert summary['level']=='SUPERVISOR' and summary['notifications']
    assert 'owner_key' not in str(summary) and 'display_name' not in str(summary)


def test_policy_application_failure_rolls_back_escalation_and_active_pointer(runtime,monkeypatch):
    from nivaran_catalog.live_policy import current
    monkeypatch.setenv('NIVARAN_ESCALATION','1')
    with runtime() as db:
        activate(db,'V2',None)
        gid,_=case(db)
    original=ladder.emit
    def fail(db,row,state,key,kind,*args,**kwargs):
        original(db,row,state,key,kind,*args,**kwargs)
        if kind=='POLICY_UPDATED':
            raise RuntimeError('synthetic failure after ownership change')
    monkeypatch.setattr(ladder,'emit',fail)
    with pytest.raises(RuntimeError),runtime() as db:
        activate(db,'V3','V2')
    with runtime() as db:
        assert current(db).version=='V2'
        assert state(db,gid)['policy_version']=='V2'
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='POLICY_UPDATED'").fetchone()['n']==0


def test_closed_older_policy_reopens_on_current_policy(runtime,monkeypatch):
    from domain.pg_repository import PostgresRepository
    from nivaran_contracts import GrievanceStatus
    monkeypatch.setenv('NIVARAN_ESCALATION','1')
    monkeypatch.setenv('NIVARAN_INCIDENT_DESKS','1')
    with runtime() as db:
        activate(db,'V2',None)
        gid,_=case(db,status='CLOSED')
        activate(db,'V3','V2')
        activate(db,'V4','V3')
        assert db.execute('SELECT ext_metadata FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()['ext_metadata']['policy_version']=='V2'
    repo=PostgresRepository(os.environ['DATABASE_URL'])
    assert repo.apply_feedback(repo.get_grievance(gid),GrievanceStatus.DISPUTED,note='Same issue remains')
    with runtime() as db:
        assert state(db,gid)['policy_version']=='V4'
        assert state(db,gid)['level']=='SUPERVISOR'


def test_pending_ack_dispute_and_watchdog_race_does_not_double_escalate(lab,monkeypatch):
    from domain.pg_repository import PostgresRepository
    from nivaran_contracts import GrievanceStatus
    monkeypatch.setenv('NIVARAN_INCIDENT_DESKS','1')
    with lab() as db:
        gid,_=case(db,status='RESOLVED_PENDING_ACK')
    repo=PostgresRepository(os.environ['DATABASE_URL'])
    grievance=repo.get_grievance(gid)
    barrier=Barrier(2)
    def feedback():
        barrier.wait(timeout=5)
        return repo.apply_feedback(grievance,GrievanceStatus.DISPUTED,note='Fault remains')
    def watchdog():
        barrier.wait(timeout=5)
        with lab() as db:
            return ladder.scan(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(feedback);b=pool.submit(watchdog)
        assert a.result(timeout=10)
        b.result(timeout=10)
    with lab() as db:
        assert state(db,gid)['level']=='SUPERVISOR'
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='ADVANCED'").fetchone()['n']==1


def test_distinct_later_dispute_is_recorded_as_new_event(lab):
    with lab() as db:
        gid,_=case(db)
        db.execute("UPDATE grievances SET dispute_count=1,status='DISPUTED' WHERE grievance_id=%s",(gid,))
        ladder.dispute(db,gid,now=T0)
        db.execute('UPDATE grievances SET dispute_count=2 WHERE grievance_id=%s',(gid,))
        ladder.dispute(db,gid,now=T0+timedelta(hours=1))
        assert state(db,gid)['level']=='SENIOR'
        assert state(db,gid)['level_due_at']==T0+timedelta(hours=7)


def test_clock_requires_timezone_and_feature_flag_preserves_legacy(lab,monkeypatch):
    with pytest.raises(ValueError):
        ladder.clock(datetime(2026,12,29))
    with lab() as db:
        gid,_=case(db)
        monkeypatch.setenv('NIVARAN_ESCALATION','0')
        assert ladder.scan(db,now=T0)==0
        assert not ladder.dispute(db,gid,now=T0)
        assert state(db,gid)['level']=='DUTY'


def test_watchdog_entrypoint_runs_ladder_with_existing_agent_alerts(lab,monkeypatch):
    import importlib.util
    from pathlib import Path
    from contextlib import contextmanager
    spec=importlib.util.spec_from_file_location('phase5_watchdog',Path(__file__).resolve().parents[3]/'services/sla-watchdog/worker.py')
    watchdog=importlib.util.module_from_spec(spec);spec.loader.exec_module(watchdog)
    @contextmanager
    def connect():
        with lab() as db:
            # The entrypoint's legacy alert helpers set their own row format.
            yield db
    monkeypatch.setattr(watchdog,'connect',connect)
    monkeypatch.setenv('NIVARAN_AGENT_WORKFLOW','1')
    with lab() as db:
        gid,_=case(db)
    assert watchdog.scan_once()>=1
    watchdog.scan_once()
    with lab() as db:
        assert state(db,gid)['level']=='SUPERVISOR'
        assert db.execute("SELECT count(*) n FROM escalation_events WHERE kind='ADVANCED'").fetchone()['n']==1


def test_replayed_delivered_outbox_does_not_duplicate_inbox_receipts(lab):
    with lab() as db:
        case(db)
        assert inbox.dispatch(db)==1
        db.execute("UPDATE outbox_events SET status='PENDING',next_attempt_at=now() WHERE event_type='ESCALATION_NOTIFY'")
        assert inbox.dispatch(db)==1
        assert db.execute('SELECT count(*) n FROM escalation_notifications').fetchone()['n']==2


def test_deadline_trigger_keys_survive_database_session_timezone_changes(lab):
    with lab() as db:
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        gid,_=case(db)
        ladder.dispute(db,gid,now=T0)
        db.execute("SET LOCAL TIME ZONE 'Asia/Kolkata'")
        assert not ladder.dispute(db,gid,now=T0)
        events=db.execute("SELECT trigger_key FROM escalation_events WHERE grievance_id=%s AND trigger_key LIKE 'service:%%'",(gid,)).fetchall()
        assert len(events)==1
        assert events[0]['trigger_key'].endswith('+00:00')
