"""Explicit-consent submission with durable, capability-authorized recovery."""
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from deps import get_repo, get_service
from domain.draft_service import DraftServiceError
from guards.auth import extract_stream_token, require_stream_token
from nivaran_contracts import ConfirmCommitResponse, GrievanceStatus

router = APIRouter(prefix='/api/intake/session',tags=['submission recovery'])


class SubmitRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    recovery_token: str = Field(min_length=43,max_length=128,pattern=r'^[A-Za-z0-9_-]+$')


def recovered(repo, draft_id, token):
    getter = getattr(repo,'recover_submission',None)
    g = getter(draft_id,token) if getter else None
    if g is None:
        return None
    return ConfirmCommitResponse(grievance_id=g.grievance_id,receipt_token=token,
        status=GrievanceStatus.SUBMITTED,submitted_at=g.submitted_at,privacy_mode=g.privacy_mode,
        policy_version=g.ext_metadata.get('policy_version'),detected_language=g.detected_language,
        needs_location_triage=g.needs_location_triage,is_compound=g.is_compound)


@router.post('/{draft_id}/submit',response_model=ConfirmCommitResponse)
def submit(draft_id: str, req: SubmitRequest, request: Request):
    if os.getenv('NIVARAN_DURABLE_INTAKE','0') != '1':
        raise HTTPException(404,'Submission recovery is disabled')
    repo = get_repo()
    result = recovered(repo,draft_id,req.recovery_token)
    if result:
        return result
    try:
        draft = require_stream_token(repo,draft_id,extract_stream_token(request,request.query_params.get('stream_token')))
        if draft.expires_at and draft.expires_at<=datetime.now(timezone.utc):
            raise DraftServiceError('This draft has expired. Start a new report.',410)
        return get_service().confirm(draft,recovery_token=req.recovery_token)
    except (DraftServiceError,HTTPException):
        # A concurrent first commit may have consumed the stream capability.
        result = recovered(repo,draft_id,req.recovery_token)
        if result:
            return result
        raise


class StartResult(BaseModel):
    model_config=ConfigDict(extra='forbid')
    channel: str = Field(pattern=r'^(WEB|APP|WHATSAPP)$')
    message_id: str = Field(min_length=1,max_length=128)
    access_token: str = Field(min_length=43,max_length=128,pattern=r'^[A-Za-z0-9_-]+$')


@router.post('/recover-start')
def recover_start(req: StartResult):
    if os.getenv('NIVARAN_DURABLE_INTAKE','0')!='1':
        raise HTTPException(404,'Draft recovery is disabled')
    from nivaran_contracts import verify_token
    draft=get_repo().get_draft_by_idempotency(f'{req.channel}:{req.message_id}')
    if not draft or not draft.stream_token_hash or not verify_token(req.access_token,draft.stream_token_hash):
        raise HTTPException(404,'No saved draft is available with this access key')
    result=get_service().resume(draft)
    return result.model_copy(update={'stream_token':req.access_token})
