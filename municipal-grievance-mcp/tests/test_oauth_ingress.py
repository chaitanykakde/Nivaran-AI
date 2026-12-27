import base64
from urllib.parse import parse_qs
import httpx
import pytest
from starlette.responses import JSONResponse


class LimiterRedis:
    async def incr(self,key):return 1
    async def expire(self,key,ttl):return True


async def echo_body(scope,receive,send):
    body=await receive()
    await JSONResponse({'body':body.get('body',b'').decode()})(scope,receive,send)


@pytest.mark.asyncio
async def test_discovery_alias_and_advertised_client_methods_match_supported_methods():
    from app.main import IngressGuard
    from app.server import mcp,cfg
    app=IngressGuard(mcp.streamable_http_app())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='https://localhost') as client:
        root_response=await client.get('/.well-known/oauth-protected-resource')
        assert root_response.headers['access-control-allow-origin']=='*'
        root=root_response.json()
        scoped=(await client.get('/.well-known/oauth-protected-resource/mcp')).json()
        assert root==scoped
        assert 'feedback' in root['scopes_supported']
        auth=(await client.get('/.well-known/oauth-authorization-server')).json()
        assert root['authorization_servers']==[auth['issuer']]
        assert set(auth['token_endpoint_auth_methods_supported'])=={'none','client_secret_post','client_secret_basic'}
        assert auth['code_challenge_methods_supported']==['S256']
        assert 'offline_access' in auth['scopes_supported']
        # Public metadata is not permission to invoke any grievance tool.
        response=await client.post('/mcp',json={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'get_departments','arguments':{}}})
        assert response.status_code==401


@pytest.mark.asyncio
async def test_basic_client_id_normalization_keeps_sdk_secret_validation_boundary(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main,'redis',LimiterRedis())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.IngressGuard(echo_body)),base_url='https://localhost') as client:
        header='Basic '+base64.b64encode(b'client-1:secret-1').decode()
        response=await client.post('/token',headers={'Authorization':header},data={'grant_type':'authorization_code','code':'code-1'})
        assert parse_qs(response.json()['body'])['client_id']==['client-1']
        response=await client.post('/token',headers={'Authorization':header},data={'client_id':'different-client'})
        # Preserve mismatch so the SDK rejects it; never replace supplied identities.
        assert parse_qs(response.json()['body'])['client_id']==['different-client']


@pytest.mark.asyncio
async def test_chunked_oversize_body_and_invalid_length_are_rejected_cleanly(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main,'redis',LimiterRedis())
    async def chunks():
        yield b'x'*9000
        yield b'x'*9000
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.IngressGuard(echo_body)),base_url='https://localhost') as client:
        assert (await client.post('/register',content=chunks())).status_code==413
        assert (await client.post('/token',headers={'content-length':'invalid'},content=b'')).status_code==400
        assert (await client.post('/token',headers={'content-length':'-1'},content=b'')).status_code==400
