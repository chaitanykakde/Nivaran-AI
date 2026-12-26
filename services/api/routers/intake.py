"""Intake session routes: start, reply, edit, confirm.

All mutating routes after /start require a valid stream_token (capability auth).
Paths follow the blueprint's /api/intake/session/* ingress group.
"""

from __future__ import annotations

from fastapi import APIRouter, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from nivaran_contracts import (
    ConfirmCommitResponse,
    DraftSessionResponse,
    EditRequest,
    ReplyRequest,
    StartSessionRequest,
)

from deps import get_repo, get_service
from guards.auth import extract_stream_token, require_stream_token
from domain.citizen_auth import optional_citizen
from guards.junklimit import JUNK_LIMIT_MESSAGE, client_ip, is_unwanted_turn, limiter

router = APIRouter(prefix="/api/intake/session", tags=["intake"])
alias_router = APIRouter(tags=["intake"])


class LocationShareRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    accuracy_meters: float | None = None
    reverse_geocoded_address: str | None = None
    draft_id: str | None = None


def _junk_block_response() -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"error": "junk_limited", "detail": JUNK_LIMIT_MESSAGE},
    )


def _guard_junk(request: Request, text: str) -> JSONResponse | None:
    ip = client_ip(request)
    if limiter.is_blocked(ip):
        return _junk_block_response()
    if is_unwanted_turn(text) and limiter.record_junk(ip):
        return _junk_block_response()
    return None


@router.post("/start", response_model=DraftSessionResponse, response_model_exclude_none=False)
def start_session(req: StartSessionRequest, request: Request):
    """Open a draft. Returns the raw stream_token ONCE; dedups by (channel, message_id)."""
    blocked = _guard_junk(request, req.text)
    if blocked is not None:
        return blocked
    resp = get_service().start_session(req)
    # If a valid citizen JWT is present, stamp the draft so the grievance is
    # linked to that citizen at confirm. Anonymous sessions leave citizen_id None.
    principal = optional_citizen(request)
    if principal is not None and resp.draft_id:
        draft = get_repo().get_draft(resp.draft_id)
        if draft is not None and getattr(draft, "citizen_id", None) is None:
            draft.citizen_id = principal.citizen_id
            get_repo().save_draft(draft)
    return resp


def _authorized_draft(request: Request, draft_id: str, stream_token: str | None):
    token = extract_stream_token(request, stream_token)
    return require_stream_token(get_repo(), draft_id, token)


@router.post("/{draft_id}/reply", response_model=DraftSessionResponse)
def reply(
    draft_id: str,
    req: ReplyRequest,
    request: Request,
    stream_token: str | None = Query(default=None),
):
    blocked = _guard_junk(request, req.text)
    if blocked is not None:
        return blocked
    draft = _authorized_draft(request, draft_id, stream_token)
    return get_service().reply(draft, req)


@router.patch("/{draft_id}/edit", response_model=DraftSessionResponse)
def edit(
    draft_id: str,
    req: EditRequest,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    return get_service().edit(draft, req)


@router.post("/{draft_id}/confirm", response_model=ConfirmCommitResponse)
def confirm(
    draft_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> ConfirmCommitResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    return get_service().confirm(draft)


@router.post("/{draft_id}/location", response_model=DraftSessionResponse)
def share_location(
    draft_id: str,
    req: LocationShareRequest,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    return get_service().apply_location(
        draft,
        latitude=req.latitude,
        longitude=req.longitude,
        accuracy_meters=req.accuracy_meters,
        reverse_geocoded_address=req.reverse_geocoded_address,
    )


@router.post("/{draft_id}/attachments", response_model=DraftSessionResponse)
async def upload_attachment(
    draft_id: str,
    request: Request,
    file: UploadFile = File(...),
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    data = await file.read()
    return get_service().add_attachment(draft, data=data, declared_mime=file.content_type)


@router.post("/{draft_id}/attachments/skip", response_model=DraftSessionResponse)
def skip_attachments(
    draft_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    return get_service().skip_supporting_images(draft)


@router.post("/{draft_id}/attachments/done", response_model=DraftSessionResponse)
def finish_attachments(
    draft_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    return get_service().finish_attachments(draft)


@router.delete("/{draft_id}/attachments/{attachment_id}", response_model=DraftSessionResponse)
def delete_attachment(
    draft_id: str,
    attachment_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    return get_service().remove_attachment(draft, attachment_id)


@alias_router.post("/intake/{draft_id}/location", response_model=DraftSessionResponse)
def share_location_alias(
    draft_id: str,
    req: LocationShareRequest,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    return share_location(draft_id, req, request, stream_token)


@alias_router.post("/intake/{draft_id}/attachments", response_model=DraftSessionResponse)
async def upload_attachment_alias(
    draft_id: str,
    request: Request,
    file: UploadFile = File(...),
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    return await upload_attachment(draft_id, request, file, stream_token)


@alias_router.post("/intake/{draft_id}/attachments/done", response_model=DraftSessionResponse)
def finish_attachments_alias(
    draft_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    return finish_attachments(draft_id, request, stream_token)


@alias_router.delete("/intake/{draft_id}/attachments/{attachment_id}", response_model=DraftSessionResponse)
def delete_attachment_alias(
    draft_id: str,
    attachment_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    return delete_attachment(draft_id, attachment_id, request, stream_token)


__all__ = ["router", "alias_router"]
