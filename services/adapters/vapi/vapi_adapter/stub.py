"""Opt-in local intake stub for delivery validation. Never imports a real repository."""
from __future__ import annotations

import os
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from nivaran_contracts import DraftSessionResponse, EditRequest, ReplyRequest, StartSessionRequest


def create_stub_app():
    if os.getenv("VAPI_STUB_ONLY") != "1":
        raise RuntimeError("Set VAPI_STUB_ONLY=1 to opt into the isolated intake stub")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # Synthetic capabilities and drafts only. No caller text/contact metadata is retained.
    drafts: dict[str, str] = {}

    def response(draft_id, *, token=None):
        return DraftSessionResponse(
            draft_id=draft_id, status="AWAITING_CONFIRM", stream_token=token,
            citizen_message="Validation stub only. No grievance will be registered.",
            draft_card={"category_id": "C006", "category_label": "Synthetic validation",
                        "scrubbed_summary": "Synthetic delivery validation; no real complaint",
                        "broad_location_taluka": "Nanded", "broad_location_locality": "Synthetic test location"},
        )

    def require(draft_id, request):
        if draft_id not in drafts:
            raise HTTPException(404, "stub draft not found")
        if request.headers.get("authorization") != "Bearer " + drafts[draft_id]:
            raise HTTPException(401, "stub capability required")

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "vapi-intake-stub", "real_submission": False}

    @app.post("/api/intake/session/start", response_model=DraftSessionResponse)
    def start(body: StartSessionRequest):
        if len(drafts) >= 100:
            raise HTTPException(429, "restart the isolated stub to clear synthetic state")
        draft_id, token = str(uuid4()), "stub-" + str(uuid4())
        drafts[draft_id] = token
        return response(draft_id, token=token)

    @app.post("/api/intake/session/{draft_id}/reply", response_model=DraftSessionResponse)
    def reply(draft_id: str, body: ReplyRequest, request: Request):
        require(draft_id, request)
        return response(draft_id)

    @app.patch("/api/intake/session/{draft_id}/edit", response_model=DraftSessionResponse)
    def edit(draft_id: str, body: EditRequest, request: Request):
        require(draft_id, request)
        return response(draft_id)

    @app.post("/api/intake/session/{draft_id}/confirm")
    def confirm(draft_id: str, request: Request):
        require(draft_id, request)
        raise HTTPException(409, "validation stub never registers a grievance")

    return app
