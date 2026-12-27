"""End-to-end REST integration against isolated FastAPI in-memory staging state.

No live DB or registration writes. Backend classification/validation and citizen
ownership are real; external provider transports are tested separately.
"""
import sys
from pathlib import Path
from uuid import uuid4
import httpx
import pytest
from mcp.server.auth.provider import AccessToken
from app.municipal_api import MunicipalAPI
from app.security import ConfirmationSigner
from app.service import Complaint,GrievanceService


@pytest.mark.asyncio
async def test_citizen_reports_confirms_tracks_and_other_account_is_denied(monkeypatch):
    root=Path(__file__).resolve().parents[2]
    for path in ['services/api','packages/contracts','packages/catalog','packages/db']:
        sys.path.insert(0,str(root/path))
    from main import app as backend
    import deps
    from config import settings
    from domain.repository import InMemoryRepository
    from domain.draft_service import DraftService
    from domain.publisher import InMemoryPublisher
    from domain.citizen_store import reset_citizen_store_for_tests
    repo=InMemoryRepository()
    monkeypatch.setattr(deps,'_repo',repo)
    monkeypatch.setattr(deps,'_service',DraftService(repo,InMemoryPublisher(),settings))
    reset_citizen_store_for_tests()
    monkeypatch.setenv('CITIZEN_JWT_SECRET','offline-e2e-citizen-test-secret')
    api=MunicipalAPI('http://staging.test',transport=httpx.ASGITransport(app=backend))
    await api.request('POST','/api/citizen/signup',data={'email':'e2e@example.test','password':'OfflineTest123'})
    login=await api.request('POST','/api/citizen/login',data={'email':'e2e@example.test','password':'OfflineTest123'})
    me=await api.request('GET','/api/citizen/me',token=login['token'])
    principal=AccessToken(token='opaque-ai-access-token',client_id='ai-client',subject=me['citizen_id'],
                          scopes=['reference','intake','status'],claims={'backend_token':login['token']})
    svc=GrievanceService(api,ConfirmationSigner('offline-test-secret-for-confirmation-32chars'))
    draft=await svc.prepare(Complaint(text='There is a water pipeline leakage at Shivaji Chowk main market in Nanded taluka.',message_id=uuid4()),principal)
    capability=draft['stream_token']
    if draft['status']!='AWAITING_CONFIRM':
        result=await api.request('POST',f"/api/intake/session/{draft['draft_id']}/reply",token=capability,
                                data={'message_id':str(uuid4()),'text':'Nanded taluka, Shivaji Chowk main market. Skip photos.'})
        draft=svc.review(result,principal,capability)
    assert draft['status']=='AWAITING_CONFIRM',draft
    created=await svc.create(draft_id=draft['draft_id'],stream_token=capability,
                             confirmation_ticket=draft['confirmation_ticket'],citizen_confirmed=True,principal=principal)
    status=await svc.status(created['grievance_id'],principal)
    assert status['grievance_id']==created['grievance_id']
    assert status['status']=='SUBMITTED'
    await api.request('POST','/api/citizen/signup',data={'email':'other@example.test','password':'OfflineTest123'})
    other=await api.request('POST','/api/citizen/login',data={'email':'other@example.test','password':'OfflineTest123'})
    attacker=principal.model_copy(update={'claims':{'backend_token':other['token']}})
    with pytest.raises(ValueError,match='unavailable for this account'):
        await svc.status(created['grievance_id'],attacker)
    reset_citizen_store_for_tests()
