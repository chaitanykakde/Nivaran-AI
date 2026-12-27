"""Anonymous external status requires a case-bound receipt capability in the body."""
from datetime import datetime,timedelta,timezone
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from main import app
import deps
from config import settings
from domain.draft_service import DraftService
from domain.publisher import InMemoryPublisher
from domain.records import GrievanceRecord
from domain.repository import InMemoryRepository


@pytest.fixture
def cases(monkeypatch):
    repo=InMemoryRepository()
    monkeypatch.setattr(deps,'_repo',repo)
    monkeypatch.setattr(deps,'_service',DraftService(repo,InMemoryPublisher(),settings))
    now=datetime.now(timezone.utc)
    first='GRV-2026-000001';second='GRV-2026-000002'
    for gid in [first,second]:
        repo.create_grievance(GrievanceRecord(grievance_id=gid,draft_id=str(uuid4()),category_id='C003',
            responsible_department_id='D002',broad_location_taluka='Nanded',submitted_at=now))
    receipt='private-test-receipt-at-least-32-characters'
    record=repo.add_receipt(first,receipt,now+timedelta(days=1))
    return TestClient(app),repo,first,second,receipt,record


def test_valid_receipt_returns_only_the_matching_case_without_writing(cases):
    client,repo,first,second,receipt,record=cases
    response=client.post(f'/api/grievances/{first}/private-status',json={'receipt_token':receipt})
    assert response.status_code==200,response.text
    assert response.json()['grievance_id']==first
    assert receipt not in response.text
    assert record.token_hash!=receipt
    assert not repo._audits
    assert len(repo._grievances)==2


def test_wrong_receipt_and_unknown_case_have_identical_denial(cases):
    client,repo,first,second,receipt,record=cases
    wrong='wrong-test-receipt-at-least-32-characters'
    responses=[
        client.post(f'/api/grievances/{first}/private-status',json={'receipt_token':wrong}),
        client.post('/api/grievances/GRV-2026-999999/private-status',json={'receipt_token':wrong}),
        client.post(f'/api/grievances/{second}/private-status',json={'receipt_token':receipt}),
    ]
    assert all(r.status_code==403 for r in responses)
    assert all(r.json()==responses[0].json() for r in responses)


def test_no_receipt_or_query_only_receipt_cannot_read_private_status(cases):
    client,repo,first,second,receipt,record=cases
    assert client.post(f'/api/grievances/{first}/private-status',json={}).status_code==422
    assert client.post(f'/api/grievances/{first}/private-status',params={'receipt_token':receipt},json={}).status_code==422
    assert client.post(f'/api/grievances/{first}/private-status',json={'receipt_token':'too-short'}).status_code==422


@pytest.mark.parametrize('state',['expired','revoked'])
def test_expired_or_revoked_receipt_cannot_read(cases,state):
    client,repo,first,second,receipt,record=cases
    if state=='expired':record.expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
    else:record.revoked=True
    response=client.post(f'/api/grievances/{first}/private-status',json={'receipt_token':receipt})
    assert response.status_code==403
