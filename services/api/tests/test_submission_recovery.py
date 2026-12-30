"""Submission result survives response loss, API replacement and concurrent retry."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from test_policy_runtime import runtime, activate
from domain.pg_repository import PostgresRepository
from domain.draft_service import DraftService
from domain.records import DraftRecord
from domain.publisher import InMemoryPublisher
from nivaran_contracts import DraftStatus, hash_token
from services.tools import reminders


def prepare(runtime,monkeypatch):
    monkeypatch.setenv('NIVARAN_DURABLE_INTAKE','1')
    with runtime() as db: activate(db,'V2',None)
    import os
    repo=PostgresRepository(os.environ['DATABASE_URL'])
    now=datetime.now(timezone.utc)
    stream='synthetic-stream-'+uuid4().hex
    d=repo.create_draft(DraftRecord(draft_id=str(uuid4()),channel='WEB',idempotency_key=str(uuid4()),
        stream_token_hash=hash_token(stream),created_at=now,updated_at=now,expires_at=now+timedelta(days=1),
        status=DraftStatus.AWAITING_CONFIRM,category_id='C001',responsible_department_id='D021',
        broad_location_taluka='Loha',address='School entrance',nearby_landmark='Municipal school entrance'))
    service=DraftService(repo,InMemoryPublisher());service.resume(d)
    from routers import recovery
    monkeypatch.setattr(recovery,'get_repo',lambda:repo)
    monkeypatch.setattr(recovery,'get_service',lambda:service)
    from main import app
    return repo,service,d,stream,TestClient(app)


def test_response_loss_restart_recovers_same_receipt_without_raw_server_tokens(runtime,monkeypatch):
    repo,service,d,stream,client=prepare(runtime,monkeypatch)
    token=uuid4().hex+uuid4().hex
    path=f'/api/intake/session/{d.draft_id}/submit'
    first=client.post(path,headers={'Authorization':'Bearer '+stream},json={'recovery_token':token})
    assert first.status_code==200,first.text
    from routers import recovery
    monkeypatch.setattr(recovery,'get_service',lambda:DraftService(repo,InMemoryPublisher()))
    second=client.post(path,json={'recovery_token':token})
    assert second.status_code==200 and second.json()['grievance_id']==first.json()['grievance_id']
    assert second.json()['receipt_token']==token
    denied=client.post(path,json={'recovery_token':uuid4().hex+uuid4().hex})
    assert denied.status_code==401
    with runtime() as db:
        assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n']==1
        op=db.execute('SELECT * FROM submission_operations').fetchone()
        assert op['recovery_hash']==hash_token(token) and token not in str(op)
        assert token not in str(db.execute('SELECT * FROM receipt_tokens').fetchall())


def test_concurrent_confirmations_return_one_reference(runtime,monkeypatch):
    repo,service,d,stream,client=prepare(runtime,monkeypatch)
    token=uuid4().hex+uuid4().hex
    def submit(_):
        return client.post(f'/api/intake/session/{d.draft_id}/submit',headers={'Authorization':'Bearer '+stream},json={'recovery_token':token})
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(submit,range(2)))
    assert [r.status_code for r in results]==[200,200],[r.text for r in results]
    assert len({r.json()['grievance_id'] for r in results})==1


def test_invalid_capability_and_expiry_cannot_recover(runtime,monkeypatch):
    repo,service,d,stream,client=prepare(runtime,monkeypatch)
    path=f'/api/intake/session/{d.draft_id}/submit'
    assert client.post(path,json={'recovery_token':'short'}).status_code==422
    with runtime() as db: db.execute("UPDATE intake_drafts SET expires_at=now()-interval '1 second' WHERE draft_id=%s",(d.draft_id,))
    result=client.post(path,headers={'Authorization':'Bearer '+stream},json={'recovery_token':uuid4().hex+uuid4().hex})
    assert result.status_code==410


def test_missing_reply_reminders_deliver_once_without_filing_or_closing(runtime,monkeypatch):
    repo,service,d,stream,client=prepare(runtime,monkeypatch)
    with runtime() as db:
        db.execute("UPDATE intake_drafts SET citizen_activity_at=now()-interval '2 hours' WHERE draft_id=%s",(d.draft_id,))
        assert reminders.scan(db)==0
        db.execute("UPDATE intake_drafts SET ext_metadata=jsonb_set(ext_metadata,'{citizen_id}',to_jsonb(%s::text)) WHERE draft_id=%s",(str(uuid4()),d.draft_id))
        assert reminders.scan(db)==1
        assert reminders.scan(db)==0
        assert reminders.dispatch(db)==1
        assert reminders.dispatch(db)==0
        assert db.execute('SELECT status FROM intake_drafts WHERE draft_id=%s',(d.draft_id,)).fetchone()['status']=='AWAITING_CONFIRM'
        assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n']==0
        assert db.execute('SELECT delivered_at FROM draft_reminders').fetchone()['delivered_at']


def test_first_draft_response_can_be_recovered_after_process_cache_loss(runtime,monkeypatch):
    repo,service,d,stream,client=prepare(runtime,monkeypatch)
    from nivaran_contracts import StartSessionRequest
    token=uuid4().hex+uuid4().hex;message_id=str(uuid4())
    result=service.start_session(StartSessionRequest(channel='WEB',message_id=message_id,draft_access_token=token,
        text='A pothole on the road at the municipal school entrance in Loha damages cars.'))
    again=DraftService(repo,InMemoryPublisher()).start_session(StartSessionRequest(channel='WEB',message_id=message_id,
        draft_access_token=token,text='Same request retried after a lost response'))
    assert again.draft_id==result.draft_id and again.stream_token==token
    recovered=client.post('/api/intake/session/recover-start',json={'channel':'WEB','message_id':message_id,'access_token':token})
    assert recovered.status_code==200,recovered.text
    assert recovered.json()['draft_id']==result.draft_id
    denied=client.post('/api/intake/session/recover-start',json={'channel':'WEB','message_id':message_id,'access_token':uuid4().hex+uuid4().hex})
    assert denied.status_code==404


def test_account_draft_is_listed_and_reopened_only_by_its_owner(runtime, monkeypatch):
    repo, service, draft, original, client = prepare(runtime, monkeypatch)
    from domain.citizen_auth import issue_token
    from domain.citizen_store import get_citizen_store
    from routers import citizen

    monkeypatch.setattr(citizen, "get_repo", lambda: repo)
    monkeypatch.setattr(citizen, "get_service", lambda: service)
    monkeypatch.setenv("CITIZEN_JWT_SECRET", "local-test-citizen-draft-key")
    store = get_citizen_store()
    owner = store.create("draft-owner@example.test", "test-only-hash")
    stranger = store.create("draft-stranger@example.test", "test-only-hash")
    with runtime() as db:
        db.execute("UPDATE intake_drafts SET ext_metadata=jsonb_set(ext_metadata,'{citizen_id}',to_jsonb(%s::text)) WHERE draft_id=%s",
                   (owner.citizen_id, draft.draft_id))
    def headers(account):
        return {"Authorization": "Bearer " + issue_token(account)[0]}
    listing = client.get("/api/citizen/drafts", headers=headers(owner))
    assert listing.is_success and listing.json()["drafts"][0]["draft_id"] == draft.draft_id
    assert client.get("/api/citizen/drafts", headers=headers(stranger)).json()["drafts"] == []
    path = f"/api/citizen/drafts/{draft.draft_id}/resume"
    assert client.post(path, headers=headers(stranger)).status_code == 404
    reopened = client.post(path, headers=headers(owner))
    assert reopened.is_success, reopened.text
    assert reopened.json()["draft_id"] == draft.draft_id
    assert repo.get_draft(draft.draft_id).stream_token_hash != hash_token(original)
    assert not listing.json()["drafts"][0]["reply_requested"]
    with runtime() as db:
        db.execute("UPDATE intake_drafts SET citizen_activity_at=now()-interval '2 hours' WHERE draft_id=%s",
                   (draft.draft_id,))
        assert reminders.scan(db) == 1
        assert reminders.dispatch(db) == 1
    assert client.get("/api/citizen/drafts", headers=headers(owner)).json()["drafts"][0]["reply_requested"]
    with runtime() as db:
        db.execute("UPDATE intake_drafts SET citizen_activity_at=now() WHERE draft_id=%s", (draft.draft_id,))
    assert not client.get("/api/citizen/drafts", headers=headers(owner)).json()["drafts"][0]["reply_requested"]
