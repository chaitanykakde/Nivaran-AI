import asyncio
import time
from uuid import uuid4
import httpx
import pytest
from mcp.server.auth.provider import AccessToken
from app.municipal_api import MunicipalAPI, MunicipalError
from app.security import BackendTokenVerifier, ConfirmationSigner, subject_key
from app.service import Complaint, GrievanceService

TOKEN='a-private-stream-capability-32-chars'
SECRET='offline-confirmation-secret-of-32-characters'


def principal(scopes=None):
    return AccessToken(token='citizen-jwt',client_id='citizen',subject='citizen-1',scopes=scopes or ['reference','intake','status'])


def test_review_cannot_be_reused_for_another_person_draft_or_capability():
    signer=ConfirmationSigner(SECRET)
    ticket=signer.issue('draft-1',TOKEN,'actor',{'category_id':'C001'})
    assert signer.verify(ticket,'draft-1',TOKEN,'actor')['category_id']=='C001'
    for draft,token,actor in [('draft-2',TOKEN,'actor'),('draft-1','other','actor'),('draft-1',TOKEN,'other')]:
        with pytest.raises(ValueError): signer.verify(ticket,draft,token,actor)
    with pytest.raises(ValueError):signer.verify(ticket+'x','draft-1',TOKEN,'actor')


def test_review_expiry(monkeypatch):
    signer=ConfirmationSigner(SECRET)
    ticket=signer.issue('draft',TOKEN,'actor',{})
    monkeypatch.setattr(time,'time',lambda: 99999999999)
    with pytest.raises(ValueError):signer.verify(ticket,'draft',TOKEN,'actor')


@pytest.mark.asyncio
async def test_registration_uses_backend_review_confirmation_and_actual_reference():
    calls=[]; draft=str(uuid4())
    def handle(request):
        calls.append(request)
        if request.url.path.endswith('/start'):
            return httpx.Response(200,json={'draft_id':draft,'stream_token':TOKEN,'status':'AWAITING_CONFIRM',
                'draft_card':{'category_id':'C001','responsible_department_id':'D001','broad_location_taluka':'Nanded'}})
        return httpx.Response(200,json={'grievance_id':'GRV-2026-009999','status':'SUBMITTED','receipt_token':'private-receipt'})
    svc=GrievanceService(MunicipalAPI('https://backend.test',transport=httpx.MockTransport(handle)),ConfirmationSigner(SECRET))
    who=principal(); complaint=Complaint(text='Drainage leak near Market Road Nanded',message_id=uuid4())
    review=await svc.prepare(complaint,who)
    assert len(calls)==1
    with pytest.raises(ValueError):
        await svc.create(draft_id=draft,stream_token=TOKEN,confirmation_ticket=review['confirmation_ticket'],citizen_confirmed=False,principal=who)
    assert len(calls)==1
    result=await svc.create(draft_id=draft,stream_token=TOKEN,confirmation_ticket=review['confirmation_ticket'],citizen_confirmed=True,principal=who)
    assert result['grievance_id']=='GRV-2026-009999'
    assert calls[-1].headers['authorization']=='Bearer '+TOKEN


@pytest.mark.asyncio
async def test_status_requires_verified_ownership_and_no_citizen_id_argument():
    requests=[]
    def handle(request):
        requests.append(request.url.path)
        return httpx.Response(200,json={'grievances':[]})
    svc=GrievanceService(MunicipalAPI('https://backend.test',transport=httpx.MockTransport(handle)),ConfirmationSigner(SECRET))
    with pytest.raises(ValueError):await svc.status('GRV-2026-000001',principal())
    assert requests==['/api/citizen/grievances']
    with pytest.raises(ValueError):await svc.status('GRV-2026-000001',principal(['reference']))
    assert len(requests)==1


@pytest.mark.asyncio
@pytest.mark.parametrize('status',[401,403,409,429,500])
async def test_backend_errors_never_become_success(status):
    api=MunicipalAPI('https://backend.test',transport=httpx.MockTransport(lambda r:httpx.Response(status,json={'secret':'must not escape'})))
    with pytest.raises(MunicipalError) as err:await api.request('POST','/api/intake/session/start',data={})
    assert str(status) in str(err.value) and 'must not escape' not in str(err.value)


@pytest.mark.asyncio
async def test_timeout_is_not_retried():
    calls=[]
    def handle(request):
        calls.append(request);raise httpx.ReadTimeout('sensitive body')
    api=MunicipalAPI('https://backend.test',transport=httpx.MockTransport(handle))
    with pytest.raises(MunicipalError,match='timed out'):await api.request('POST','/api/intake/session/start')
    assert len(calls)==1


@pytest.mark.asyncio
async def test_authentication_and_scope_separation():
    api=MunicipalAPI('https://backend.test',transport=httpx.MockTransport(lambda r:httpx.Response(401,json={})))
    verifier=BackendTokenVerifier(api,'service-secret','https://mcp.test/mcp')
    assert await verifier.verify_token('bad') is None
    assert 'status' not in (await verifier.verify_token('service-secret')).scopes


@pytest.mark.parametrize('text',['','short'])
def test_invalid_fields(text):
    with pytest.raises(ValueError):Complaint(text=text,message_id=uuid4())


@pytest.mark.asyncio
async def test_official_sdk_tool_discovery():
    from app.server import mcp
    tools=await mcp.list_tools()
    names={t.name for t in tools}
    assert {'classify_grievance','get_departments','get_categories','get_locations','get_wards','prepare_grievance','reply_to_grievance','create_grievance','get_grievance_status','submit_grievance_feedback'}==names
    create=next(t for t in tools if t.name=='create_grievance')
    assert create.inputSchema['properties']['citizen_confirmed']['default'] is False
    assert create.annotations.readOnlyHint is False


def test_streamable_http_auth_and_discovery():
    from starlette.testclient import TestClient
    from app.server import mcp
    headers={'Accept':'application/json, text/event-stream','Content-Type':'application/json'}
    with TestClient(mcp.streamable_http_app(),base_url='http://localhost') as client:
        body={'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}}
        assert client.post('/mcp',json=body,headers=headers).status_code==401
        headers['Authorization']='Bearer offline-test-service-token'
        r=client.post('/mcp',json=body,headers=headers)
        assert r.status_code==200,r.text
        assert len(r.json()['result']['tools'])==10


@pytest.mark.asyncio
async def test_resolution_feedback_requires_scope_ownership_and_explicit_citizen_choice():
    calls=[]
    def handle(request):
        calls.append(request)
        if request.method=='GET':
            return httpx.Response(200,json={'grievances':[{'grievance_id':'GRV-2026-000001'}]})
        return httpx.Response(200,json={'grievance_id':'GRV-2026-000001','status':'CLOSED','accepted':True})
    svc=GrievanceService(MunicipalAPI('https://backend.test',transport=httpx.MockTransport(handle)),ConfirmationSigner(SECRET))
    who=principal(['reference','intake','status','feedback'])
    with pytest.raises(ValueError):await svc.feedback('GRV-2026-000001','CONFIRM',False,who)
    assert not calls
    with pytest.raises(ValueError):await svc.feedback('GRV-2026-000001','CONFIRM',True,principal())
    assert not calls
    result=await svc.feedback('GRV-2026-000001','CONFIRM',True,who)
    assert result['status']=='CLOSED'
    assert calls[-1].url.path.endswith('/feedback')

@pytest.mark.asyncio
async def test_categories_tool_is_read_only_and_calls_reference_endpoint(monkeypatch):
    from app import server
    calls = []
    async def authorize(action):
        calls.append(action)
    async def request(method, path):
        calls.append((method,path))
        return {'categories':[{'category_id':'C003','label':'Water supply','department_id':'D002'}]}
    monkeypatch.setattr(server,'authorize',authorize)
    monkeypatch.setattr(server.api,'request',request)
    result = await server.get_categories()
    assert result['categories'][0]['category_id'] == 'C003'
    assert calls == ['get_categories',('GET','/api/reference/categories')]
    tool = next(t for t in await server.mcp.list_tools() if t.name == 'get_categories')
    assert tool.annotations.readOnlyHint is True
    assert tool.meta['securitySchemes'][0]['scopes'] == ['reference']
