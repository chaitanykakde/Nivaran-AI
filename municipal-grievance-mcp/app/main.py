"""Bound OAuth ingress and expose truthful, client-compatible discovery metadata."""
import base64
import binascii
import hashlib
import os
import time
from urllib.parse import parse_qsl, urlencode, unquote

from mcp.server.auth.routes import build_metadata
from starlette.responses import JSONResponse
from .server import mcp, redis, cfg
from .oauth import SCOPES


class IngressGuard:
    """Bound unauthenticated OAuth bodies before parsing credentials or creating clients."""
    body_limit = 16384
    metadata_headers = {
        'Cache-Control': 'no-store',
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, OPTIONS',
        'Access-Control-Allow-Headers': 'Authorization, Content-Type, MCP-Protocol-Version',
    }

    def __init__(self, application):
        self.application = application

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.application(scope, receive, send)
        path = scope.get('path', '')
        if path in {'/.well-known/oauth-protected-resource', '/.well-known/oauth-protected-resource/mcp'}:
            return await JSONResponse({
                'resource': str(cfg.public_url),
                'authorization_servers': [str(mcp.settings.auth.issuer_url)],
                'scopes_supported': SCOPES,
                'bearer_methods_supported': ['header'],
            }, headers=self.metadata_headers)(scope, receive, send)
        if path == '/.well-known/oauth-authorization-server':
            auth = mcp.settings.auth
            metadata = build_metadata(auth.issuer_url, auth.service_documentation_url,
                                      auth.client_registration_options, auth.revocation_options)
            document = metadata.model_dump(mode='json', exclude_none=True)
            # SDK 1.30 accepts public clients, but omits `none` from this advertisement.
            document['token_endpoint_auth_methods_supported'] = ['none', 'client_secret_post', 'client_secret_basic']
            if auth.revocation_options and auth.revocation_options.enabled:
                document['revocation_endpoint_auth_methods_supported'] = ['none', 'client_secret_post', 'client_secret_basic']
            return await JSONResponse(document, headers=self.metadata_headers)(scope, receive, send)
        if path not in {'/connect', '/register', '/token', '/authorize', '/revoke'}:
            return await self.application(scope, receive, send)

        headers = dict(scope.get('headers', []))
        try:
            length = int(headers.get(b'content-length', b'0') or b'0')
        except (ValueError, TypeError):
            return await JSONResponse({'error': 'invalid_request'}, status_code=400)(scope, receive, send)
        if length < 0:
            return await JSONResponse({'error': 'invalid_request'}, status_code=400)(scope, receive, send)
        if length > self.body_limit:
            return await JSONResponse({'error': 'request_too_large'}, status_code=413)(scope, receive, send)

        ip = scope.get('client', ('unknown', 0))[0]
        if os.getenv('MCP_TRUST_PROXY_HEADERS') == '1' and headers.get(b'x-forwarded-for'):
            ip = headers[b'x-forwarded-for'].decode().split(',')[-1].strip()
        key = 'mcp:ingress:' + hashlib.sha256(f'{ip}:{path}:{int(time.time()) // 60}'.encode()).hexdigest()
        try:
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, 120)
        except Exception:
            return await JSONResponse({'error': 'temporarily_unavailable'}, status_code=503)(scope, receive, send)
        if count > 30:
            return await JSONResponse({'error': 'rate_limited'}, status_code=429,
                                      headers={'Retry-After': '60'})(scope, receive, send)

        # Buffer at most 16 KiB. Raising from receive would otherwise become a 500.
        body = bytearray()
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            body.extend(message.get('body', b''))
            if len(body) > self.body_limit:
                return await JSONResponse({'error': 'request_too_large'}, status_code=413)(scope, receive, send)
            if not message.get('more_body', False):
                break

        # RFC 6749 permits Basic credentials without a duplicate client_id form field.
        # SDK 1.30 requires the duplicate; supply it from the same authenticated header.
        # The SDK still validates the client secret and rejects any client-ID mismatch.
        if path in {'/token', '/revoke'} and headers.get(b'authorization', b'').lower().startswith(b'basic '):
            try:
                credentials = base64.b64decode(headers[b'authorization'][6:], validate=True).decode()
                client_id = unquote(credentials.split(':', 1)[0])
                if ':' not in credentials or not client_id:
                    raise ValueError('invalid Basic credentials')
                fields = parse_qsl(body.decode(), keep_blank_values=True)
                if not any(name == 'client_id' for name, value in fields):
                    fields.append(('client_id', client_id))
                    body = bytearray(urlencode(fields).encode())
            except (ValueError, UnicodeError, binascii.Error):
                return await JSONResponse({'error': 'invalid_client'}, status_code=401)(scope, receive, send)

        delivered = False
        async def replay_body():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
            return await receive()
        return await self.application(scope, replay_body, send)


app = IngressGuard(mcp.streamable_http_app())
