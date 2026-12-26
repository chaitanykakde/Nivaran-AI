import hashlib
import hmac
import json
import time
import base64
from mcp.server.auth.provider import AccessToken


def subject_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class BackendTokenVerifier:
    """Existing citizen JWT validation; an optional service token has no citizen identity.

    This is bearer authentication, not an OAuth authorization server. Public account
    connection requires an approved OAuth issuer and account linkage (see security review).
    """
    def __init__(self, api, service_token: str, resource: str):
        self.api, self.service_token, self.resource = api, service_token, resource

    async def verify_token(self, token: str):
        if not token or len(token) > 8192:
            return None
        if self.service_token and hmac.compare_digest(token, self.service_token):
            return AccessToken(token=token, client_id='municipal-service', scopes=['reference', 'intake'],
                               resource=self.resource, subject='service')
        try:
            user = await self.api.request('GET', '/api/citizen/me', token=token)
        except ValueError:
            return None
        if not user.get('citizen_id'):
            return None
        return AccessToken(token=token, client_id='municipal-citizen', scopes=['reference', 'intake', 'status'],
                           resource=self.resource, subject=str(user['citizen_id']))


class ConfirmationSigner:
    def __init__(self, secret: str):
        if len(secret) < 32:
            raise ValueError('A persistent confirmation secret of at least 32 characters is required')
        self.secret = secret.encode()

    def issue(self, draft_id: str, stream_token: str, actor: str, card: dict) -> str:
        payload = json.dumps({'draft_id': draft_id, 'capability': subject_key(stream_token),
                              'actor': actor, 'card': card, 'expires': int(time.time()) + 900},
                             sort_keys=True, separators=(',', ':')).encode()
        encoded = base64.urlsafe_b64encode(payload).decode()
        signature = hmac.new(self.secret, encoded.encode(), hashlib.sha256).hexdigest()
        return encoded + '.' + signature

    def verify(self, ticket: str, draft_id: str, stream_token: str, actor: str) -> dict:
        try:
            encoded, signature = ticket.rsplit('.', 1)
            expected = hmac.new(self.secret, encoded.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected):
                raise ValueError
            data = json.loads(base64.urlsafe_b64decode(encoded))
            if (data['expires'] < time.time() or data['draft_id'] != draft_id or
                    data['capability'] != subject_key(stream_token) or data['actor'] != actor):
                raise ValueError
            return data['card']
        except (ValueError, KeyError, TypeError):
            raise ValueError('Invalid or expired review. Prepare the draft again and ask for confirmation.') from None
