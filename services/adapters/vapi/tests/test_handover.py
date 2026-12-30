"""A future cutoff keeps old call state on its original bridge without token export."""
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from vapi_adapter.config import Settings
from vapi_adapter.main import create_app

SECRET='synthetic-handover-only-credential-value'
AUTH={'Authorization':'Bearer '+SECRET}
NOW=1800000000.0


def config(**overrides):
    return Settings(webhook_secret=SECRET,assistant_id='test-assistant',org_id='test-org',
                    legacy_url='http://127.0.0.1:8002',cutover_at=NOW+600,**overrides)


def message(created):
    return {'message':{'type':'status-update','status':'in-progress','call':{
        'id':str(uuid4()),'assistantId':'test-assistant','orgId':'test-org','type':'webCall',
        'createdAt':datetime.fromtimestamp(created,UTC).isoformat(),
    }}}


def test_earlier_call_reaches_original_bridge_with_same_id_and_no_new_session():
    seen=[]
    def legacy(request):
        seen.append(request)
        assert request.url.host=='127.0.0.1' and request.url.port==8002
        assert request.headers['authorization']==AUTH['Authorization']
        return httpx.Response(200,json={'acknowledged':True})
    app=create_app(config(),transport=httpx.MockTransport(legacy),clock=lambda:NOW)
    old=message(NOW-60)
    with TestClient(app) as client:
        r=client.post('/webhooks/vapi',headers=AUTH,json=old)
        assert r.status_code==200 and r.json()=={'acknowledged':True}
        assert not app.state.bridge.sessions
    assert len(seen)==1 and seen[0].read().decode().find(old['message']['call']['id'])>=0


def test_new_call_after_cutoff_never_uses_old_bridge():
    clock=[NOW]
    def no_legacy(request):
        pytest.fail('New generation must not use the legacy endpoint')
    app=create_app(config(),transport=httpx.MockTransport(no_legacy),clock=lambda:clock[0])
    with TestClient(app) as client:
        clock[0]=NOW+601
        fresh=message(clock[0])
        assert client.post('/webhooks/vapi',headers=AUTH,json=fresh).status_code==200
        assert fresh['message']['call']['id'] in app.state.bridge.sessions


@pytest.mark.parametrize('failure',['timeout','server','redirect','malformed'])
def test_uncertain_old_call_cannot_fall_back_to_new_draft(failure,caplog):
    def legacy(request):
        if failure=='timeout':raise httpx.ReadTimeout('private-legacy-detail')
        if failure=='server':return httpx.Response(500,text='private-legacy-detail')
        if failure=='redirect':return httpx.Response(302,headers={'Location':'https://untrusted.example'})
        return httpx.Response(200,text='private-legacy-detail')
    app=create_app(config(),transport=httpx.MockTransport(legacy),clock=lambda:NOW)
    with TestClient(app) as client:
        r=client.post('/webhooks/vapi',headers=AUTH,json=message(NOW-20))
        assert r.status_code==503
        assert not app.state.bridge.sessions
        assert 'private-legacy-detail' not in r.text+caplog.text


@pytest.mark.parametrize('change',[{'assistantId':'wrong'},{'orgId':'wrong'},{'id':'invalid'},{'type':'outboundPhoneCall'}])
def test_untrusted_call_scope_is_checked_before_relay(change):
    def forbidden(request):pytest.fail('Invalid call was forwarded')
    app=create_app(config(),transport=httpx.MockTransport(forbidden),clock=lambda:NOW)
    with TestClient(app) as client:
        body=message(NOW-20);body['message']['call'].update(change)
        assert client.post('/webhooks/vapi',headers=AUTH,json=body).status_code==400
        assert client.post('/webhooks/vapi',json=message(NOW-20)).status_code==401


def test_expired_pre_cutoff_call_never_reaches_retired_bridge():
    def forbidden(request):pytest.fail('Expired call was forwarded')
    app=create_app(config(),transport=httpx.MockTransport(forbidden),clock=lambda:NOW+2401)
    with TestClient(app) as client:
        assert client.post('/webhooks/vapi',headers=AUTH,json=message(NOW)).status_code==400


@pytest.mark.parametrize('url',['https://public.example','http://localhost:8002','http://127.0.0.1:8002/private','http://127.0.0.1:8002?token=x'])
def test_legacy_relay_cannot_target_an_arbitrary_origin(url):
    with pytest.raises(ValueError):
        Settings(webhook_secret=SECRET,assistant_id='a',org_id='o',legacy_url=url,cutover_at=NOW)


def test_private_relay_requires_an_address_owned_by_this_machine(monkeypatch):
    import socket
    from vapi_adapter.config import local_relay_host

    bound=[]
    class Probe:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def bind(self,address): bound.append(address)
    monkeypatch.setattr(socket,'socket',lambda *args:Probe())
    assert local_relay_host('172.31.42.122')
    assert bound==[('172.31.42.122',0)]
    assert not local_relay_host('0.0.0.0')
    assert not local_relay_host('224.0.0.1')
    assert not local_relay_host('8.8.8.8')
    assert not local_relay_host('server.internal')


def test_private_relay_refuses_another_machine(monkeypatch):
    import socket
    from vapi_adapter.config import local_relay_host

    class Probe:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def bind(self,address): raise OSError('Cannot assign requested address')
    monkeypatch.setattr(socket,'socket',lambda *args:Probe())
    assert not local_relay_host('10.0.0.12')
    with pytest.raises(ValueError):
        Settings(webhook_secret=SECRET,assistant_id='a',org_id='o',legacy_url='http://10.0.0.12:8002',cutover_at=NOW)
