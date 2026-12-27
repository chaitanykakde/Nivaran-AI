"""OAuth 2.1 account bridge using the existing citizen login API and SDK endpoints.

PKCE, redirect matching and grant validation are handled by the official SDK.
Opaque grants are hashed for lookup; Redis payloads containing delegated backend
JWTs are encrypted. No citizen ID or backend credential is accepted from an LLM.
"""
import base64
import hashlib
import html
import json
import secrets
import time
from datetime import datetime
from urllib.parse import urlencode, urlparse
from cryptography.fernet import Fernet, InvalidToken
from mcp.server.auth.provider import AccessToken, AuthorizationCode, RefreshToken, TokenError, RegistrationError
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.responses import HTMLResponse, RedirectResponse
from .security import subject_key

SCOPES=['reference','intake','status','feedback','offline_access']


class CitizenOAuthProvider:
    def __init__(self, api, redis, secret, public_url, service_token=''):
        self.api,self.redis=api,redis
        self.cipher=Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))
        self.resource=public_url
        self.issuer=public_url.removesuffix('/mcp')
        self.service_token=service_token

    def key(self,kind,token):return f'mcp:oauth:{kind}:{subject_key(token)}'

    async def put(self,kind,token,data,ttl):
        expiry = None if ttl is None else max(1, int(ttl))
        await self.redis.set(self.key(kind,token),self.cipher.encrypt(json.dumps(data).encode()),ex=expiry)

    async def get(self,kind,token,consume=False):
        key=self.key(kind,token)
        raw=await (self.redis.getdel(key) if consume else self.redis.get(key))
        if raw is None:return None
        try:return json.loads(self.cipher.decrypt(raw))
        except (InvalidToken,ValueError):return None

    async def get_client(self,client_id):
        data=await self.get('client',client_id)
        return OAuthClientInformationFull.model_validate(data) if data else None

    async def register_client(self,client_info):
        for uri in client_info.redirect_uris or []:
            parsed=urlparse(str(uri))
            if parsed.fragment or parsed.username or parsed.password:
                raise RegistrationError('invalid_redirect_uri','Redirect URI cannot contain credentials or fragments')
            if parsed.scheme!='https' and not (parsed.scheme=='http' and parsed.hostname in {'localhost','127.0.0.1','::1'}):
                raise RegistrationError('invalid_redirect_uri','HTTPS or loopback redirect required')
        if client_info.token_endpoint_auth_method not in {'none','client_secret_basic','client_secret_post'}:
            raise RegistrationError('invalid_client_metadata','Unsupported authentication method')
        await self.put('client',client_info.client_id,client_info.model_dump(mode='json'),None)

    async def authorize(self,client,params):
        if params.resource and params.resource!=self.resource:
            from mcp.server.auth.provider import AuthorizeError
            raise AuthorizeError('invalid_request','Resource must match this MCP server')
        handle=secrets.token_urlsafe(32)
        await self.put('pending',handle,{'client_id':client.client_id,'client_name':client.client_name or 'AI assistant',
                                       'params':params.model_dump(mode='json')},600)
        return self.issuer+'/connect?'+urlencode({'request_id':handle})

    async def load_authorization_code(self,client,authorization_code):
        data=await self.get('code',authorization_code)
        if not data or data['client_id']!=client.client_id or data['grant']['expires_at'] <= time.time():return None
        return AuthorizationCode(code=authorization_code,**data['grant'])

    async def exchange_authorization_code(self,client,authorization_code):
        data=await self.get('code',authorization_code.code,consume=True)
        if not data or data['client_id']!=client.client_id:
            raise TokenError('invalid_grant','Authorization code expired or used')
        return await self.issue(client.client_id,data.get('backend_token'),authorization_code.scopes,data['backend_expires'],data['subject'],anonymous=bool(data.get('anonymous')))

    async def issue(self,client_id,backend_token,scopes,backend_expires,subject,*,anonymous=False):
        if anonymous:
            if backend_token is not None or not subject.startswith('anonymous:'):
                raise TokenError('invalid_grant','Invalid anonymous delegation')
            backend_expires=min(backend_expires,time.time()+3600)
        remaining=int(backend_expires-time.time())
        if remaining<=0:raise TokenError('invalid_grant','Citizen session expired; sign in again')
        access,refresh,family=secrets.token_urlsafe(32),secrets.token_urlsafe(32),secrets.token_urlsafe(24)
        data={'client_id':client_id,'backend_token':backend_token,'backend_expires':backend_expires,
              'scopes':scopes,'subject':subject,'family':family,'access_hash':subject_key(access),'refresh_hash':subject_key(refresh),
              'access_expires':int(time.time())+min(900,remaining),'anonymous':anonymous}
        await self.put('access',access,data,min(900,remaining))
        await self.put('refresh',refresh,data,remaining)
        return OAuthToken(access_token=access,expires_in=min(900,remaining),scope=' '.join(scopes),refresh_token=refresh)

    async def load_refresh_token(self,client,refresh_token):
        data=await self.get('refresh',refresh_token)
        if not data or data['client_id']!=client.client_id or data['backend_expires'] <= time.time():return None
        return RefreshToken(token=refresh_token,client_id=client.client_id,scopes=data['scopes'],
                            expires_at=int(data['backend_expires']),resource=self.resource,subject=data['subject'])

    async def exchange_refresh_token(self,client,refresh_token,scopes):
        # Validate before consuming so a transient backend outage or invalid scope
        # does not destroy a healthy connection. GETDEL remains the replay boundary.
        data=await self.get('refresh',refresh_token.token)
        if not data or data['client_id']!=client.client_id:
            raise TokenError('invalid_grant','Refresh token expired or used')
        if not set(scopes).issubset(data['scopes']):
            raise TokenError('invalid_scope','Scope escalation refused')
        if data.get('anonymous'):
            if data.get('backend_token') is not None or not data['subject'].startswith('anonymous:'):
                raise TokenError('invalid_grant','Invalid anonymous delegation')
        else:
            try:
                user=await self.api.request('GET','/api/citizen/me',token=data['backend_token'])
            except ValueError:
                raise TokenError('invalid_grant','Citizen session unavailable; retry or sign in again') from None
            if str(user.get('citizen_id'))!=data['subject']:
                raise TokenError('invalid_grant','Citizen session identity changed; sign in again')
        data=await self.get('refresh',refresh_token.token,consume=True)
        if not data or data['client_id']!=client.client_id:
            raise TokenError('invalid_grant','Refresh token expired or used')
        await self.redis.delete('mcp:oauth:access:'+data['access_hash'])
        return await self.issue(client.client_id,data.get('backend_token'),scopes,data['backend_expires'],data['subject'],anonymous=bool(data.get('anonymous')))

    async def load_access_token(self,token):
        import hmac
        if self.service_token and hmac.compare_digest(token,self.service_token):
            return AccessToken(token=token,client_id='municipal-service',subject='service',
                               scopes=['reference','intake'],resource=self.resource)
        data=await self.get('access',token)
        if not data or data.get('access_expires', data['backend_expires']) <= time.time():return None
        if data.get('anonymous'):
            if data.get('backend_token') is not None or not data['subject'].startswith('anonymous:'):
                return None
            claims={'anonymous':True}
        else:
            try:user=await self.api.request('GET','/api/citizen/me',token=data['backend_token'])
            except ValueError:return None
            if str(user.get('citizen_id'))!=data['subject']:return None
            claims={'backend_token':data['backend_token']}
        return AccessToken(token=token,client_id=data['client_id'],subject=data['subject'],scopes=data['scopes'],
                           expires_at=min(int(data['backend_expires']),int(data.get('access_expires',time.time()+900))),resource=self.resource,
                           claims=claims)

    async def revoke_token(self,token):
        kind='refresh' if isinstance(token,RefreshToken) else 'access'
        data=await self.get(kind,token.token,consume=True)
        if data:
            await self.redis.delete('mcp:oauth:access:'+data['access_hash'],'mcp:oauth:refresh:'+data['refresh_hash'])

    @staticmethod
    def consent_cookie(handle):
        # Parallel assistant consent tabs must not overwrite each other's nonce.
        return 'mcp_login_csrf_' + hashlib.sha256(handle.encode()).hexdigest()[:32]

    async def login_page(self,request,error=''):
        handle=request.query_params.get('request_id','')
        pending=await self.get('pending',handle)
        if not pending:return HTMLResponse('Connection expired. Start again from your AI assistant.',status_code=400)
        nonce=secrets.token_urlsafe(24)
        await self.put('csrf',nonce,{'request_id':handle},600)
        scopes=pending['params'].get('scopes') or ['reference','intake','status','feedback']
        body=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Connect Nivaran AI</title><style>body{{font:16px system-ui;background:#f5f6fc;color:#182139;margin:0;display:grid;min-height:100vh;place-items:center}}main{{max-width:430px;margin:24px;padding:36px;background:white;border:1px solid #e2e8f0;border-radius:24px;box-shadow:0 20px 60px #312e8110}}h1{{font-size:28px}}label{{display:block;margin-top:18px}}input{{box-sizing:border-box;width:100%;padding:14px;border:1px solid #cbd5e1;border-radius:12px;margin-top:8px;font:inherit}}button{{width:100%;padding:15px;background:#4f46e5;color:white;border:0;border-radius:12px;font:inherit;margin-top:24px;cursor:pointer}}p{{line-height:1.6}}small{{color:#64748b}}</style>
<main><small>NIVARAN AI · SECURE ACCOUNT CONNECTION</small><h1>Connect your citizen account</h1>
<p>Allow <strong>{html.escape(pending['client_name'])}</strong> to access municipal reference data, prepare and submit requests after your confirmation, view your own grievance status, and send your resolution confirmation or dispute after you approve it.</p>
<p role="alert">{html.escape(error)}</p><form method="post" action="/connect?{urlencode({'request_id':handle})}">
<input type="hidden" name="csrf" value="{html.escape(nonce)}"><label>Email<input name="email" type="email" autocomplete="username" required maxlength="254"></label>
<label>Password<input name="password" type="password" autocomplete="current-password" required maxlength="200"></label>
<button type="submit" name="mode" value="account">Sign in and authorize</button>
<button type="submit" name="mode" value="anonymous" formnovalidate>Continue anonymously</button></form><p><small>Use your citizen account for account-linked requests and verified email updates. Or continue anonymously and keep your receipt private. Your password is sent only to the municipal sign-in service. You can revoke this connection in your AI assistant. Scope: {html.escape(' '.join(scopes))}.</small></p></main></html>'''
        response=HTMLResponse(body,headers={'Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'})
        response.set_cookie(self.consent_cookie(handle),nonce,secure=True,httponly=True,samesite='lax',max_age=600,path='/connect')
        return response

    async def connect(self,request):
        if request.method=='GET':return await self.login_page(request)
        if int(request.headers.get('content-length','0'))>8192:return HTMLResponse('Request too large',status_code=413)
        form=await request.form(max_fields=5)
        csrf=str(form.get('csrf',''));handle=request.query_params.get('request_id','')
        if not secrets.compare_digest(csrf,request.cookies.get(self.consent_cookie(handle),'')):
            return HTMLResponse('Invalid sign-in request',status_code=403)
        state=await self.get('csrf',csrf,consume=True)
        if not state or state['request_id']!=handle:return HTMLResponse('Connection expired',status_code=403)
        pending=await self.get('pending',handle)
        if not pending:return HTMLResponse('Connection expired',status_code=400)
        anonymous=str(form.get('mode','account'))=='anonymous'
        if anonymous:
            backend_token=None
            backend_expires=time.time()+3600
            subject='anonymous:'+secrets.token_urlsafe(24)
        else:
            email,password=str(form.get('email','')),str(form.get('password',''))
            if len(email)>254 or len(password)>200:return HTMLResponse('Invalid credentials',status_code=400)
            try:
                login=await self.api.request('POST','/api/citizen/login',data={'email':email,'password':password})
                user=await self.api.request('GET','/api/citizen/me',token=login['token'])
                backend_token=login['token']
                backend_expires=datetime.fromisoformat(login['expires_at']).timestamp()
                subject=str(user['citizen_id'])
            except (ValueError,KeyError):return await self.login_page(request,'Sign-in failed. Check your details and try again.')
        # One consent transaction can issue only one code, even on concurrent submits.
        pending=await self.get('pending',handle,consume=True)
        if not pending:return HTMLResponse('Connection already completed',status_code=409)
        params=pending['params'];code=secrets.token_urlsafe(32)
        grant={'scopes':params.get('scopes') or ['reference','intake','status','feedback'], 'expires_at':time.time()+120,
               'client_id':pending['client_id'],'code_challenge':params['code_challenge'],
               'redirect_uri':params['redirect_uri'],'redirect_uri_provided_explicitly':params['redirect_uri_provided_explicitly'],
               'resource':self.resource,'subject':subject}
        await self.put('code',code,{'client_id':pending['client_id'],'grant':grant,'backend_token':backend_token,
                                  'backend_expires':backend_expires,'subject':subject,'anonymous':anonymous},120)
        redirect=params['redirect_uri'];query={'code':code}
        if params.get('state') is not None:query['state']=params['state']
        response=RedirectResponse(redirect+('&' if '?' in redirect else '?')+urlencode(query),status_code=303,
                                  headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})
        response.delete_cookie(self.consent_cookie(handle),path='/connect')
        return response
