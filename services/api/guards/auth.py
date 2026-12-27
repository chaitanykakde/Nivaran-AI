"""stream_token capability auth (guest live loop).

The raw token is issued once on /start and verified against the SHA-256 hash in
``intake_drafts``. Accepted as ``Authorization: Bearer <token>`` or ``?stream_token=``.
"""

from __future__ import annotations

from fastapi import HTTPException, Request

from nivaran_contracts import verify_token

from domain.records import DraftRecord
from domain.repository import Repository


def extract_stream_token(request: Request, token_query: str | None) -> str | None:
    auth = request.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return token_query


def require_stream_token(repo: Repository, draft_id: str, token: str | None) -> DraftRecord:
    draft = repo.get_draft(draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="draft not found")
    if not draft.stream_token_hash or not verify_token(token or "", draft.stream_token_hash):
        raise HTTPException(status_code=401, detail="invalid or missing stream_token")
    return draft


__all__ = ["extract_stream_token", "require_stream_token"]
