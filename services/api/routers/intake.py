"""Intake session routes: start, reply, edit, confirm.

All mutating routes after /start require a valid stream_token (capability auth).
Paths follow the blueprint's /api/intake/session/* ingress group.
"""

from __future__ import annotations

from concurrent.futures import Future
from contextlib import closing
from hashlib import sha256
import json
from threading import Lock
from time import monotonic

import httpx
from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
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
from domain.draft_service import DraftServiceError
from domain.citizen_auth import optional_citizen
from domain.reply_stream import provider_deltas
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
    principal = optional_citizen(request)
    if request.headers.get("authorization") and principal is None:
        raise DraftServiceError("Sign in again or continue anonymously", 401)
    return get_service().start_session(req, citizen_id=principal.citizen_id if principal else None)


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


class ChatReply(ReplyRequest):
    draft_id: str = Field(min_length=1, max_length=100)


_chat_lock = Lock()
_chat_turns: dict[str, tuple[float, Future]] = {}


def _chat_turn(req: StartSessionRequest | ChatReply, request: Request):
    # Stream and fallback share the same in-flight turn, including the first draft's
    # one-time capability. The replay key includes the caller's authorization.
    key = sha256(json.dumps([
        req.model_dump(mode="json"), request.headers.get("authorization"),
        request.headers.get("x-stream-token"), request.query_params.get("stream_token"),
    ], sort_keys=True).encode()).hexdigest()
    now = monotonic()
    with _chat_lock:
        for item, (expiry, task) in list(_chat_turns.items()):
            if task.done() and expiry <= now:
                del _chat_turns[item]
        entry = _chat_turns.get(key)
        if entry is None:
            if len(_chat_turns) >= 512:
                raise DraftServiceError("Chat is busy. Please try again.", 503)
            future = Future()
            _chat_turns[key] = (now + 120, future)
        else:
            future = entry[1]
    if entry is not None:
        return future.result()
    try:
        result = (
            reply(req.draft_id, ReplyRequest(text=req.text, message_id=req.message_id),
                  request, request.query_params.get("stream_token"))
            if isinstance(req, ChatReply) else start_session(req, request)
        )
        future.set_result(result)
        return result
    except Exception as exc:
        future.set_exception(exc)
        raise


@alias_router.post("/api/intake/chat", response_model=DraftSessionResponse)
def chat(req: StartSessionRequest | ChatReply, request: Request):
    return _chat_turn(req, request)


def _event(name, body):
    return f"event: {name}\ndata: {json.dumps(body, ensure_ascii=False)}\n\n"


@alias_router.post("/api/intake/chat/stream")
def chat_stream(req: StartSessionRequest | ChatReply, request: Request):
    def events():
        yield ": connected\n\n"
        try:
            result = _chat_turn(req, request)
            if isinstance(result, JSONResponse):
                yield _event("error", {"status_code": result.status_code, **json.loads(result.body)})
                return
            payload = result.model_dump(mode="json")
            text = result.citizen_message or "\n".join(result.questions or [])
            offset = 0
            reply_source = "validated_reply"
            if not text.lstrip().startswith(("{", "[", "```")):
                # A second model call may only relay the exact answer Intake
                # finalized. Reject any divergence before a token is sent.
                if text and payload.get("privacy_mode") != "MASKED_RELAY":
                    try:
                        with closing(provider_deltas(text)) as tokens:
                            for token in tokens:
                                if not text.startswith(token, offset):
                                    break
                                offset += len(token)
                                yield _event("delta", {"text": token})
                                if offset == len(text):
                                    reply_source = "provider_tokens"
                                    break
                    except (ValueError, OSError, httpx.HTTPError):
                        pass
                if offset < len(text):
                    yield _event("delta", {"text": text[offset:]})
            yield _event("done", {**payload, "reply_text": text, "reply_source": reply_source})
        except DraftServiceError as error:
            yield _event("error", {"status_code": error.status_code, "detail": str(error)})
        except HTTPException as error:
            yield _event("error", {"status_code": error.status_code, "detail": error.detail})
        except Exception:
            yield _event("error", {"detail": "The intake response could not be completed."})

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no",
    })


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


@router.post("/{draft_id}/location-review", response_model=DraftSessionResponse)
def request_location_review(draft_id: str, request: Request, stream_token: str | None = Query(default=None)):
    return get_service().request_location_review(_authorized_draft(request, draft_id, stream_token))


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
