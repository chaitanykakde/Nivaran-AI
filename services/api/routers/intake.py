"""Intake session routes: start, reply, edit, confirm.

All mutating routes after /start require a valid stream_token (capability auth).
Paths follow the blueprint's /api/intake/session/* ingress group.
"""

from __future__ import annotations

from concurrent.futures import Future
from hashlib import sha256
import json
import logging
import re
from queue import Empty, SimpleQueue
from threading import Lock, Thread
from time import monotonic

from fastapi import APIRouter, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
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
from domain.intake_confirmation import citizen_approved
from domain.citizen_auth import optional_citizen
from domain.turn_progress import listen
from guards.junklimit import JUNK_LIMIT_MESSAGE, client_ip, is_unwanted_turn, limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/intake/session", tags=["intake"])
alias_router = APIRouter(tags=["intake"])


class LocationShareRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    accuracy_meters: float | None = None
    draft_id: str | None = None


def _junk_block_response(ip: str) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(limiter.retry_after(ip))},
        content={"error": "junk_limited", "detail": JUNK_LIMIT_MESSAGE},
    )


def _guard_junk(request: Request, text: str) -> JSONResponse | None:
    ip = client_ip(request)
    if limiter.is_blocked(ip):
        return _junk_block_response(ip)
    if is_unwanted_turn(text) and limiter.record_junk(ip):
        return _junk_block_response(ip)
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
def reply(draft_id: str, req: ReplyRequest, request: Request):
    return _chat_turn(ChatReply(draft_id=draft_id, **req.model_dump()), request)


def _reply(draft_id: str, req: ReplyRequest, request: Request, stream_token: str | None):
    draft = _authorized_draft(request, draft_id, stream_token)
    if not (draft.status.value == "AWAITING_CONFIRM" and citizen_approved(req.text)):
        blocked = _guard_junk(request, req.text)
        if blocked is not None:
            return blocked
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
            _reply(req.draft_id, ReplyRequest(text=req.text, message_id=req.message_id),
                  request, request.query_params.get("stream_token"))
            if isinstance(req, ChatReply) else start_session(req, request)
        )
        future.set_result(result)
        return result
    except Exception as exc:
        if not isinstance(exc, (DraftServiceError, HTTPException)):
            # Let the citizen's retry run again after an unexpected failure.
            with _chat_lock:
                _chat_turns.pop(key, None)
        future.set_exception(exc)
        raise


@alias_router.post("/api/intake/chat", response_model=DraftSessionResponse)
def chat(req: StartSessionRequest | ChatReply, request: Request):
    return _chat_turn(req, request)


def _event(name, body):
    return f"event: {name}\ndata: {json.dumps(body, ensure_ascii=False)}\n\n"


def _reply_chunks(text: str) -> list[str]:
    """Send the validated reply in sentence pieces so the client can show it as it arrives."""
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    for match in re.finditer(r"[।.!?]+(?:\s+|$)", text):
        chunks.append(text[start:match.end()])
        start = match.end()
    if start < len(text):
        chunks.append(text[start:])
    return chunks


@alias_router.post("/api/intake/chat/stream")
def chat_stream(req: StartSessionRequest | ChatReply, request: Request):
    updates: SimpleQueue = SimpleQueue()

    def work():
        listen(lambda stage: updates.put(("progress", stage)))
        try:
            updates.put(("result", _chat_turn(req, request)))
        except Exception as error:  # noqa: BLE001 - reported to the citizen below
            updates.put(("failed", error))

    def events():
        yield ": connected\n\n"
        # The turn finishes and is saved even if the citizen's connection drops.
        Thread(target=work, name="intake-turn", daemon=True).start()
        while True:
            try:
                kind, value = updates.get(timeout=10)
            except Empty:
                yield ": waiting\n\n"
                continue
            if kind != "progress":
                break
            yield _event("progress", {"stage": value})
        if kind == "failed":
            if isinstance(value, DraftServiceError):
                yield _event("error", {"status_code": value.status_code, "detail": str(value)})
            elif isinstance(value, HTTPException):
                yield _event("error", {"status_code": value.status_code, "detail": value.detail})
            else:
                logger.error("Intake chat turn failed", exc_info=value)
                yield _event("error", {"detail": "The intake response could not be completed."})
            return
        if isinstance(value, JSONResponse):
            yield _event("error", {"status_code": value.status_code, **json.loads(value.body)})
            return
        text = value.citizen_message or "\n".join(value.questions or [])
        if text and not text.lstrip().startswith(("{", "[", "```")):
            for chunk in _reply_chunks(text):
                yield _event("delta", {"text": chunk})
        yield _event("done", {**value.model_dump(mode="json"), "reply_text": text, "reply_source": "validated_reply"})

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no",
    })


@router.get("/{draft_id}", response_model=DraftSessionResponse)
def resume(
    draft_id: str,
    request: Request,
    response: Response,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    """Reopen an unfinished draft after the citizen's page was reloaded."""
    response.headers["Cache-Control"] = "no-store"
    return get_service().resume(_authorized_draft(request, draft_id, stream_token))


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


from nivaran_contracts.schemas import PolicyAnswersRequest


@router.post("/{draft_id}/policy-answers", response_model=DraftSessionResponse)
def policy_answers(draft_id: str, req: PolicyAnswersRequest, request: Request,
                   stream_token: str | None = Query(default=None)):
    return get_service().policy_answers(_authorized_draft(request,draft_id,stream_token),req)


@router.post("/{draft_id}/location", response_model=DraftSessionResponse)
def share_location(
    draft_id: str,
    req: LocationShareRequest,
    request: Request,
    response: Response,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    draft = _authorized_draft(request, draft_id, stream_token)
    response.headers["Cache-Control"] = "no-store"
    return get_service().apply_location(
        draft,
        latitude=req.latitude,
        longitude=req.longitude,
        accuracy_meters=req.accuracy_meters,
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
    data = await file.read()

    def save():
        draft = _authorized_draft(request, draft_id, stream_token)
        return get_service().add_attachment(draft, data=data, declared_mime=file.content_type)

    # The photo check calls a model. Keep it off the event loop so other
    # citizens, and the other photos of this report, are not held up.
    return await run_in_threadpool(save)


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
    response: Response,
    stream_token: str | None = Query(default=None),
) -> DraftSessionResponse:
    return share_location(draft_id, req, request, response, stream_token)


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
