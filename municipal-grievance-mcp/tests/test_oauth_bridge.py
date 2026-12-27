import base64,hashlib,json,time
from urllib.parse import urlparse,parse_qs,urlencode
import pytest,httpx
from pydantic import AnyUrl
from mcp.server.auth.provider import AuthorizationParams,TokenError
from mcp.shared.auth import OAuthClientInformationFull
from app.oauth import CitizenOAuthProvider
from app.municipal_api import MunicipalAPI


class MemoryRedis:
    def __init__(self):self.values={}
    async def set(self,key,value,ex=None):self.values[key]=value
    async def get(self,key):return self.values.get(key)
    async def getdel(self,key):return self.values.pop(key,None)
    async def delete(self,*keys):
        for key in keys:self.values.pop(key,None)


def setup():
    redis=MemoryRedis()
    api=MunicipalAPI('https://backend.test',transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'citizen_id':'citizen-1'})))
    provider=CitizenOAuthProvider(api,redis,'a-private-encryption-secret-of-32-chars','https://municipal.test/mcp')
    client=OAuthClientInformationFull(client_id='client-1',client_name='Assistant',redirect_uris=[AnyUrl('https://client.test/callback')],token_endpoint_auth_method='none')
    return provider,redis,client


@pytest.mark.asyncio
async def test_oauth_bridge_encrypts_delegation_and_rotates_refresh_tokens():
    provider,redis,client=setup()
    await provider.register_client(client)
    assert (await provider.get_client(client.client_id)).client_name=='Assistant'
    token=await provider.issue(client.client_id,'private-backend-jwt',['reference','intake','status'],time.time()+3600,'citizen-1')
    assert all(b'private-backend-jwt' not in value for value in redis.values.values())
    principal=await provider.load_access_token(token.access_token)
    assert principal.claims['backend_token']=='private-backend-jwt'
    refresh=await provider.load_refresh_token(client,token.refresh_token)
    new=await provider.exchange_refresh_token(client,refresh,['reference'])
    assert await provider.load_access_token(token.access_token) is None
    assert await provider.load_refresh_token(client,token.refresh_token) is None
    assert (await provider.load_access_token(new.access_token)).scopes==['reference']
    await provider.revoke_token(await provider.load_access_token(new.access_token))
    assert await provider.load_refresh_token(client,new.refresh_token) is None


@pytest.mark.asyncio
async def test_scope_escalation_and_wrong_client_are_rejected():
    provider,redis,client=setup()
    token=await provider.issue(client.client_id,'jwt',['reference'],time.time()+3600,'citizen-1')
    refresh=await provider.load_refresh_token(client,token.refresh_token)
    with pytest.raises(TokenError):await provider.exchange_refresh_token(client,refresh,['status'])
    other=client.model_copy(update={'client_id':'other'})
    assert await provider.load_refresh_token(other,token.refresh_token) is None


@pytest.mark.asyncio
async def test_authorize_binds_resource_redirect_pkce_and_state():
    provider,redis,client=setup()
    params=AuthorizationParams(state='client-csrf-state',scopes=['reference','intake'],code_challenge='pkce-challenge',
                               redirect_uri=AnyUrl('https://client.test/callback'),redirect_uri_provided_explicitly=True,
                               resource='https://municipal.test/mcp')
    url=await provider.authorize(client,params)
    handle=parse_qs(urlparse(url).query)['request_id'][0]
    pending=await provider.get('pending',handle)
    assert pending['params']['code_challenge']=='pkce-challenge'
    assert pending['params']['state']=='client-csrf-state'
    params.resource='https://attacker.test/mcp'
    with pytest.raises(Exception):await provider.authorize(client,params)


@pytest.mark.asyncio
async def test_registration_rejects_insecure_non_loopback_redirect():
    provider,redis,client=setup()
    client.redirect_uris=[AnyUrl('http://attacker.test/callback')]
    with pytest.raises(Exception):await provider.register_client(client)


@pytest.mark.asyncio
async def test_authorization_code_is_single_use():
    provider,redis,client=setup()
    from mcp.server.auth.provider import AuthorizationCode
    grant={'client_id':client.client_id,'scopes':['reference'],'expires_at':time.time()+120,
           'code_challenge':'challenge','redirect_uri':'https://client.test/callback',
           'redirect_uri_provided_explicitly':True,'resource':provider.resource,'subject':'citizen-1'}
    await provider.put('code','private-code',{'client_id':client.client_id,'grant':grant,
                                           'backend_token':'jwt','backend_expires':time.time()+3600,'subject':'citizen-1'},120)
    code=await provider.load_authorization_code(client,'private-code')
    token=await provider.exchange_authorization_code(client,code)
    assert token.access_token
    with pytest.raises(TokenError):await provider.exchange_authorization_code(client,code)


def test_complete_oauth_http_code_exchange_with_pkce_and_replay_refusal(monkeypatch):
    from datetime import datetime,timedelta,timezone
    import re
    from starlette.testclient import TestClient
    from app.server import oauth,mcp,cfg
    memory=MemoryRedis()
    def backend(request):
        if request.url.path.endswith('/login'):
            return httpx.Response(200,json={'token':'staging-backend-session','expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()})
        return httpx.Response(200,json={'citizen_id':'staging-citizen'})
    monkeypatch.setattr(oauth,'redis',memory)
    monkeypatch.setattr(oauth,'api',MunicipalAPI('https://staging.test',transport=httpx.MockTransport(backend)))
    monkeypatch.setattr(oauth,'issuer','https://localhost')
    # The SDK requires a fresh session manager for each distinct ASGI lifespan.
    monkeypatch.setattr(mcp,'_session_manager',None)
    verifier='a-long-pkce-verifier-with-at-least-forty-three-characters'
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    with TestClient(mcp.streamable_http_app(),base_url='https://localhost') as client:
        registration=client.post('/register',json={'redirect_uris':['https://client.test/callback'],'token_endpoint_auth_method':'none','scope':'reference intake status','grant_types':['authorization_code','refresh_token'],'response_types':['code']})
        assert registration.status_code==201,registration.text
        client_id=registration.json()['client_id']
        response=client.get('/authorize',params={'client_id':client_id,'redirect_uri':'https://client.test/callback',
            'response_type':'code','scope':'reference intake status','code_challenge':challenge,'code_challenge_method':'S256',
            'state':'original-client-state','resource':str(cfg.public_url)},follow_redirects=False)
        page=client.get(response.headers['location'])
        csrf=re.search(r'name="csrf" value="([^"]+)"',page.text).group(1)
        handle=parse_qs(urlparse(str(page.url)).query)['request_id'][0]
        authorized=client.post('/connect?'+urlencode({'request_id':handle}),data={'csrf':csrf,'email':'staging@example.test','password':'not-saved'},follow_redirects=False)
        assert authorized.status_code==303,authorized.text
        callback=parse_qs(urlparse(authorized.headers['location']).query)
        assert callback['state']==['original-client-state']
        token_data={'grant_type':'authorization_code','client_id':client_id,'code':callback['code'][0],
                    'code_verifier':verifier,'redirect_uri':'https://client.test/callback','resource':str(cfg.public_url)}
        token=client.post('/token',data=token_data)
        assert token.status_code==200,token.text
        access=token.json()['access_token']
        assert client.post('/token',data=token_data).status_code==400
        tools=client.post('/mcp',headers={'Authorization':'Bearer '+access,'Accept':'application/json, text/event-stream'},
                          json={'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}})
        assert tools.status_code==200,tools.text
        assert len(tools.json()['result']['tools'])==10


@pytest.mark.asyncio
async def test_invalid_refresh_scope_does_not_consume_valid_refresh_token():
    provider,redis,client=setup()
    issued=await provider.issue(client.client_id,'jwt',['reference'],time.time()+3600,'citizen-1')
    refresh=await provider.load_refresh_token(client,issued.refresh_token)
    with pytest.raises(TokenError):await provider.exchange_refresh_token(client,refresh,['feedback'])
    assert await provider.load_refresh_token(client,issued.refresh_token) is not None


@pytest.mark.asyncio
async def test_refresh_rejects_changed_backend_identity_without_consuming_grant():
    provider,redis,client=setup()
    issued=await provider.issue(client.client_id,'jwt',['reference'],time.time()+3600,'citizen-1')
    refresh=await provider.load_refresh_token(client,issued.refresh_token)
    provider.api=MunicipalAPI('https://backend.test',transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'citizen_id':'different-person'})))
    with pytest.raises(TokenError):await provider.exchange_refresh_token(client,refresh,['reference'])
    assert await provider.load_refresh_token(client,issued.refresh_token) is not None


@pytest.mark.asyncio
async def test_access_expiry_is_fixed_and_redirect_fragments_are_rejected(monkeypatch):
    provider,redis,client=setup()
    now=time.time()
    issued=await provider.issue(client.client_id,'jwt',['reference'],now+3600,'citizen-1')
    first=await provider.load_access_token(issued.access_token)
    monkeypatch.setattr(time,'time',lambda:now+500)
    later=await provider.load_access_token(issued.access_token)
    assert first.expires_at==later.expires_at
    monkeypatch.setattr(time,'time',lambda:now+901)
    assert await provider.load_access_token(issued.access_token) is None
    client.redirect_uris=[AnyUrl('https://client.test/callback#fragment')]
    with pytest.raises(Exception):await provider.register_client(client)


@pytest.mark.asyncio
async def test_anonymous_delegation_is_expiring_client_bound_and_never_calls_citizen_api():
    provider,redis,client=setup()
    calls=[]
    def forbidden(request):
        calls.append(request)
        raise AssertionError('Anonymous OAuth must not impersonate an account')
    provider.api=MunicipalAPI('https://backend.test',transport=httpx.MockTransport(forbidden))
    subject='anonymous:random-subject-from-the-server'
    issued=await provider.issue(client.client_id,None,['reference','intake','status','feedback'],time.time()+86400,subject,anonymous=True)
    record=await provider.get('refresh',issued.refresh_token)
    assert record['backend_expires']<=time.time()+3600
    principal=await provider.load_access_token(issued.access_token)
    assert principal.subject==subject
    assert principal.claims=={'anonymous':True}
    refresh=await provider.load_refresh_token(client,issued.refresh_token)
    rotated=await provider.exchange_refresh_token(client,refresh,['reference','intake'])
    assert (await provider.load_access_token(rotated.access_token)).subject==subject
    assert not calls
    with pytest.raises(TokenError):
        await provider.issue(client.client_id,'citizen-jwt',['reference'],time.time()+3600,'citizen-1',anonymous=True)


def test_anonymous_consent_http_flow_requires_csrf_and_ignores_supplied_citizen_identity(monkeypatch):
    import re
    from starlette.testclient import TestClient
    from app.server import oauth,mcp,cfg
    memory=MemoryRedis()
    def forbidden(request):raise AssertionError('Anonymous consent must not invoke account login')
    monkeypatch.setattr(oauth,'redis',memory)
    monkeypatch.setattr(oauth,'api',MunicipalAPI('https://backend.test',transport=httpx.MockTransport(forbidden)))
    monkeypatch.setattr(oauth,'issuer','https://localhost')
    monkeypatch.setattr(mcp,'_session_manager',None)
    verifier='another-long-pkce-verifier-with-more-than-forty-three-characters'
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    with TestClient(mcp.streamable_http_app(),base_url='https://localhost') as client:
        registered=client.post('/register',json={'redirect_uris':['https://client.test/callback'],'token_endpoint_auth_method':'none','scope':'reference intake status feedback'}).json()
        response=client.get('/authorize',params={'client_id':registered['client_id'],'redirect_uri':'https://client.test/callback','response_type':'code',
            'scope':'reference intake status feedback','code_challenge':challenge,'code_challenge_method':'S256','resource':str(cfg.public_url)},follow_redirects=False)
        form=client.get(response.headers['location'])
        assert 'formnovalidate>Continue anonymously' in form.text
        csrf=re.search(r'name="csrf" value="([^"]+)"',form.text).group(1)
        assert client.post(str(form.url),data={'mode':'anonymous','csrf':'forged'},follow_redirects=False).status_code==403
        authorized=client.post(str(form.url),data={'mode':'anonymous','csrf':csrf,'citizen_id':'victim-citizen'},follow_redirects=False)
        assert authorized.status_code==303,authorized.text
        code=parse_qs(urlparse(authorized.headers['location']).query)['code'][0]
        result=client.post('/token',data={'grant_type':'authorization_code','client_id':registered['client_id'],'code':code,
            'code_verifier':verifier,'redirect_uri':'https://client.test/callback','resource':str(cfg.public_url)})
        assert result.status_code==200,result.text
        # Inspect through the real provider using the client's portal, not forged claims.
        principal=client.portal.call(oauth.load_access_token,result.json()['access_token'])
        assert principal.subject.startswith('anonymous:') and principal.subject!='victim-citizen'
        assert principal.claims=={'anonymous':True}

@pytest.mark.asyncio
async def test_parallel_consent_transactions_keep_separate_csrf_cookies():
    """Two assistant tabs in one browser must both retain their own consent nonce."""
    import re
    from starlette.applications import Starlette
    from starlette.routing import Route
    provider, redis, client = setup()
    params = AuthorizationParams(state='synthetic-state', scopes=['reference'],
        code_challenge='synthetic-challenge', redirect_uri=AnyUrl('https://client.test/callback'),
        redirect_uri_provided_explicitly=True, resource=provider.resource)
    urls = [await provider.authorize(client, params) for _ in range(2)]
    app = Starlette(routes=[Route('/connect', provider.connect, methods=['GET', 'POST'])])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='https://municipal.test') as browser:
        pages = [await browser.get(url) for url in urls]
        nonces = [re.search(r'name="csrf" value="([^"]+)"', page.text).group(1) for page in pages]
        handles = [parse_qs(urlparse(url).query)['request_id'][0] for url in urls]
        assert len({provider.consent_cookie(handle) for handle in handles}) == 2
        # A nonce from the other tab must fail without consuming the valid nonce.
        wrong = await browser.post(urls[0], data={'csrf':nonces[1], 'mode':'anonymous'})
        assert wrong.status_code == 403
        for url, nonce in zip(urls, nonces):
            response = await browser.post(url, data={'csrf':nonce, 'mode':'anonymous'}, follow_redirects=False)
            assert response.status_code == 303
            assert parse_qs(urlparse(response.headers['location']).query)['state'] == ['synthetic-state']
            replay = await browser.post(url, data={'csrf':nonce, 'mode':'anonymous'})
            assert replay.status_code == 403

@pytest.mark.asyncio
async def test_consent_without_cookie_is_rejected():
    from starlette.requests import Request
    provider, _, _ = setup()
    async def receive():
        return {'type':'http.request', 'body':b'csrf=synthetic&mode=anonymous'}
    request = Request({'type':'http', 'method':'POST', 'path':'/connect',
        'query_string':b'request_id=synthetic', 'headers':[(b'content-type',b'application/x-www-form-urlencoded')]}, receive)
    assert (await provider.connect(request)).status_code == 403
