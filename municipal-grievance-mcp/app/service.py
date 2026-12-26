from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from .municipal_api import MunicipalError
from .security import subject_key


class Complaint(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=10, max_length=8000)
    message_id: UUID
    language_code: str = Field(default='en', pattern='^(en|hi|mr)$')
    privacy_requested: bool = False


class GrievanceService:
    def __init__(self, api, signer):
        self.api, self.signer = api, signer

    async def prepare(self, complaint: Complaint, principal):
        data = complaint.model_dump(mode='json')
        data.update(channel='WEB')
        # Namespace idempotency by authenticated actor; never accept a citizen ID.
        data['message_id'] = 'mcp:' + subject_key(principal.subject or principal.token) + ':' + data['message_id']
        token = (principal.claims or {}).get('backend_token')
        if token is None and 'status' in principal.scopes and not (principal.claims or {}).get('anonymous'):
            token = principal.token
        result = await self.api.request('POST', '/api/intake/session/start', token=token, data=data)
        return self.review(result, principal)

    def review(self, result, principal, stream_token=None):
        capability = result.get('stream_token') or stream_token
        if result.get('status') == 'AWAITING_CONFIRM' and capability:
            result['confirmation_ticket'] = self.signer.issue(result['draft_id'], capability,
                                                             subject_key(principal.token), result['draft_card'])
            result['next_step'] = 'Show this exact draft to the citizen and ask for explicit confirmation. Do not register yet.'
        else:
            result['next_step'] = 'Ask the backend questions and collect missing fields. Do not claim registration.'
        return result

    async def create(self, *, draft_id, stream_token, confirmation_ticket, citizen_confirmed, principal):
        if citizen_confirmed is not True:
            raise MunicipalError('Explicit citizen confirmation is required before registration.')
        card = self.signer.verify(confirmation_ticket, draft_id, stream_token, subject_key(principal.token))
        result = await self.api.request('POST', f'/api/intake/session/{draft_id}/confirm', token=stream_token)
        if not result.get('grievance_id') or not result.get('status'):
            raise MunicipalError('Backend did not confirm registration. Do not claim success.')
        result['responsible_department_id'] = card.get('responsible_department_id')
        return result

    async def require_owner(self, grievance_id, principal):
        if 'status' not in principal.scopes:
            raise MunicipalError('A verified citizen account connection is required for private status lookup.')
        owned = await self.api.request('GET', '/api/citizen/grievances', token=(principal.claims or {}).get('backend_token', principal.token))
        if not any(x.get('grievance_id') == grievance_id for x in owned.get('grievances', [])):
            raise MunicipalError('Grievance unavailable for this account.')
        return (principal.claims or {}).get('backend_token', principal.token)

    async def status(self, grievance_id, principal, receipt_token=None):
        if receipt_token:
            return await self.api.request('POST', f'/api/grievances/{grievance_id}/private-status',
                                          data={'receipt_token': receipt_token})
        if (principal.claims or {}).get('anonymous'):
            raise MunicipalError('Anonymous tracking requires the private receipt token returned at registration.')
        await self.require_owner(grievance_id, principal)
        return await self.api.request('GET', f'/api/grievances/{grievance_id}')

    async def feedback(self, grievance_id, decision, citizen_confirmed, principal, receipt_token=None):
        if 'feedback' not in principal.scopes:
            raise MunicipalError('Reconnect with the feedback scope to respond to resolution updates.')
        if citizen_confirmed is not True:
            raise MunicipalError('Ask the citizen explicitly whether the reported problem is resolved before sending feedback.')
        if decision not in {'CONFIRM', 'DISPUTE'}:
            raise MunicipalError('Feedback must be CONFIRM or DISPUTE.')
        if receipt_token:
            await self.status(grievance_id, principal, receipt_token)
            token = None
        else:
            if (principal.claims or {}).get('anonymous'):
                raise MunicipalError('Anonymous resolution feedback requires the private case receipt.')
            token = await self.require_owner(grievance_id, principal)
        result = await self.api.request('POST', f'/api/grievances/{grievance_id}/feedback',
                                        token=token, data={'decision': decision, 'receipt_token': receipt_token})
        if result.get('accepted') is not True or result.get('grievance_id') != grievance_id:
            raise MunicipalError('Backend did not accept resolution feedback.')
        return result
