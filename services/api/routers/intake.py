"""Intake session routes: start, reply, edit, confirm.

All mutating routes after /start require a valid stream_token (capability auth).
Paths follow the blueprint's /api/intake/session/* ingress group.
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from nivaran_contracts import (
    ConfirmCommitResponse,
    DraftSessionResponse,
    EditRequest,
    ReplyRequest,
    StartSessionRequest,
)

from deps import get_repo, get_service
from guards.auth import extract_stream_token, require_stream_token

router = APIRouter(prefix="/api/intake/session", tags=["intake"])


@router.post("/start", response_model=DraftSessionResponse, response_model_exclude_none=False)
def start_session(req: StartSessionRequest) -> DraftSessionResponse:
    """Open a draft. Returns the raw stream_token ONCE; dedups by (channel, message_id)."""
    return get_service().start_session(req)


def _authorized_draft(request: Request, draft_id: str, stream_token: str | None):
    token = extract_stream_token(request, stream_token)
    return require_stream_token(get_repo(), draft_id, token)


@router.post("/{draft_id}/reply", response_model=DraftSessionResponse)
def reply(
    draft_id: str,
    req: ReplyRequest,
    request: Request,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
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


__all__ = ["router"]
