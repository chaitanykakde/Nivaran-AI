"""MCP anonymous grants carry no citizen credential; receipt checks stay backend-authoritative."""
import json
from uuid import uuid4
import httpx
import pytest
from mcp.server.auth.provider import AccessToken
from app.municipal_api import MunicipalAPI,MunicipalError
from app.security import ConfirmationSigner
from app.service import Complaint,GrievanceService

RECEIPT='private-receipt-generated-at-registration'
GID='GRV-2026-000001'


def principal():
    return AccessToken(token='opaque-anonymous-oauth-access-token',client_id='ai-client',
        subject='anonymous:server-generated-random-subject',scopes=['reference','intake','status','feedback'],
        claims={'anonymous':True})


def service(handler):
    return GrievanceService(MunicipalAPI('https://backend.test',transport=httpx.MockTransport(handler)),
        ConfirmationSigner('offline-confirmation-signing-secret-32-chars'))


@pytest.mark.asyncio
async def test_anonymous_prepare_never_sends_opaque_oauth_token_as_citizen_bearer():
    calls=[]
    def backend(request):
        calls.append(request)
        assert 'authorization' not in request.headers
        assert json.loads(request.content)['channel']=='WEB'
        return httpx.Response(200,json={'draft_id':str(uuid4()),'status':'NEEDS_INFO','questions':['Where is the issue?']})
    await service(backend).prepare(Complaint(text='Water pipeline is leaking near the market.',message_id=uuid4()),principal())
    assert len(calls)==1
    assert calls[0].url.path=='/api/intake/session/start'


@pytest.mark.asyncio
async def test_anonymous_status_without_receipt_denied_before_backend_lookup():
    def forbidden(request):raise AssertionError('A guessed ID must not trigger a public status read')
    with pytest.raises(MunicipalError,match='receipt'):
        await service(forbidden).status(GID,principal())


@pytest.mark.asyncio
async def test_anonymous_status_verifies_receipt_in_body_without_auth_or_query_string():
    calls=[]
    def backend(request):
        calls.append(request)
        assert request.method=='POST'
        assert request.url.path==f'/api/grievances/{GID}/private-status'
        assert not request.url.query
        assert 'authorization' not in request.headers
        assert json.loads(request.content)=={'receipt_token':RECEIPT}
        return httpx.Response(200,json={'grievance_id':GID,'status':'IN_REVIEW'})
    status=await service(backend).status(GID,principal(),RECEIPT)
    assert status['status']=='IN_REVIEW' and len(calls)==1


@pytest.mark.asyncio
async def test_anonymous_feedback_needs_explicit_choice_and_receipt():
    def forbidden(request):raise AssertionError('Feedback must not be sent without consent and receipt')
    svc=service(forbidden)
    with pytest.raises(MunicipalError,match='explicitly'):
        await svc.feedback(GID,'CONFIRM',False,principal(),RECEIPT)
    with pytest.raises(MunicipalError,match='receipt'):
        await svc.feedback(GID,'DISPUTE',True,principal())


@pytest.mark.asyncio
async def test_bad_receipt_cannot_be_used_to_send_resolution_feedback():
    calls=[]
    def backend(request):
        calls.append(request)
        return httpx.Response(403,json={'detail':'Valid case receipt required'})
    with pytest.raises(MunicipalError):
        await service(backend).feedback(GID,'DISPUTE',True,principal(),'wrong-private-receipt')
    assert len(calls)==1
    assert calls[0].url.path.endswith('/private-status')


@pytest.mark.asyncio
@pytest.mark.parametrize('decision,status',[('CONFIRM','CLOSED'),('DISPUTE','DISPUTED')])
async def test_valid_receipt_feedback_verifies_case_then_calls_existing_feedback(decision,status):
    calls=[]
    def backend(request):
        calls.append(request)
        assert 'authorization' not in request.headers
        data=json.loads(request.content)
        assert data['receipt_token']==RECEIPT
        if request.url.path.endswith('/private-status'):
            return httpx.Response(200,json={'grievance_id':GID,'status':'RESOLVED_PENDING_ACK'})
        assert data['decision']==decision
        return httpx.Response(200,json={'grievance_id':GID,'status':status,'accepted':True})
    result=await service(backend).feedback(GID,decision,True,principal(),RECEIPT)
    assert result['status']==status
    assert len(calls)==2 and calls[1].url.path.endswith('/feedback')
