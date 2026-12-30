"""Direct AI endpoint: run the intake agent on a complaint and return its analysis.

POST /api/intake/agent/analyze  — PII-scrubs the text, then runs the LangGraph
agent (real LLM + live catalog) when NIVARAN_USE_AGENT=1, else a deterministic
keyword fallback. Returns category/department routing, urgency, privacy posture,
confidence, policy locks, grouped questions, scrubbed text, and the AI_SYSTEM
audit payload. For integration/testing by other services and agents.
"""

from __future__ import annotations

import hashlib
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from nivaran_contracts.i18n import detect_lang, tr
from nivaran_contracts.validation import validate_complaint_text

from deps import get_intake_service
from domain.classify import LOW_CONFIDENCE_CATEGORIES, classify, extract_taluka
from guards.cache import TTLCache
from guards.junklimit import JUNK_LIMIT_MESSAGE, client_ip, is_unwanted_turn, limiter
from security import scrub

router = APIRouter(prefix="/api/intake/agent", tags=["agent"])

# De-dup identical analyze requests for a short window (avoids repeat LLM calls).
_analyze_cache = TTLCache(ttl=300)


class AnalyzeRequest(BaseModel):
    text: str = Field(..., description="Raw complaint text; PII is scrubbed server-side.")
    channel: str = "WEB"
    language: str | None = Field(default=None, description="Citizen language (en|hi|mr) for clarifications.")


class AnalyzeResponse(BaseModel):
    mode: str  # "llm_agent" (real LLM) or "deterministic" (keyword fallback)
    category_id: str | None = None
    category_label: str | None = None
    department_id: str | None = None
    urgency: str = "MEDIUM"
    privacy_mode: str | None = None
    anon_relay_token: str | None = None
    confidence: float | None = None
    human_review: bool | None = None
    sensitive: bool | None = None
    identity_hiding: bool | None = None
    broad_location_taluka: str | None = None
    questions: list[str] = []
    scrubbed_text: str = ""
    audit: dict | None = None


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest, request: Request):
    ip = client_ip(request)
    if limiter.is_blocked(ip):
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(limiter.retry_after(ip))},
            content={"error": "junk_limited", "detail": JUNK_LIMIT_MESSAGE},
        )
    # Completeness gate: junk/insufficient input -> ask for a description (no LLM call).
    ok, _reason = validate_complaint_text(req.text)
    if not ok:
        if is_unwanted_turn(req.text) and limiter.record_junk(ip):
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(limiter.retry_after(ip))},
                content={"error": "junk_limited", "detail": JUNK_LIMIT_MESSAGE},
            )
        return JSONResponse(status_code=200, content={
            "mode": "needs_more_info",
            "questions": [tr("describe", detect_lang(req.text, req.language))],
            "scrubbed_text": "",
        })

    # De-dup: identical (channel, text) within the TTL returns the cached result.
    key = hashlib.sha256(f"{req.channel}|{req.text.strip()}".encode("utf-8")).hexdigest()
    cached = _analyze_cache.get(key)
    if cached is not None:
        return cached

    scrubbed = scrub(req.text).scrubbed_text
    svc = get_intake_service()

    if svc is not None:
        state = svc.start_intake(f"analyze-{uuid.uuid4()}", req.channel, scrubbed)
        slots = state.get("extracted_slots", {})
        _cat_id = slots.get("category_id")
        if not _cat_id or _cat_id in LOW_CONFIDENCE_CATEGORIES:
            # Agent could only reach the generic coordination bucket -> ask for a
            # clearer description instead of returning a low-confidence classification.
            return JSONResponse(status_code=200, content={
                "mode": "needs_more_info",
                "questions": [tr("describe", detect_lang(req.text, req.language))],
                "scrubbed_text": scrubbed,
            })
        locks = state.get("policy_locks", {})
        cat = svc.catalog.get_category(slots.get("category_id")) if slots.get("category_id") else None
        resp = AnalyzeResponse(
            mode="llm_agent",
            category_id=slots.get("category_id"),
            category_label=(f"{cat.category} / {cat.subcategory}" if cat else None),
            department_id=slots.get("responsible_department_id"),
            urgency=slots.get("urgency", "MEDIUM"),
            privacy_mode=slots.get("privacy_mode"),
            anon_relay_token=slots.get("anon_relay_token"),
            confidence=state.get("confidence"),
            human_review=locks.get("human_review"),
            sensitive=locks.get("sensitive"),
            identity_hiding=locks.get("identity_hiding"),
            broad_location_taluka=slots.get("broad_location_taluka"),
            questions=state.get("pending_questions", []),
            scrubbed_text=scrubbed,
            audit=state.get("audit_payload"),
        )
    else:
        # Offline/default: deterministic keyword classifier (no LLM, no DB).
        pol = classify(scrubbed)
        if pol is None:
            # No civic category matched -> ask for a clearer description (no grievance filed).
            return JSONResponse(status_code=200, content={
                "mode": "needs_more_info",
                "questions": [tr("describe", detect_lang(req.text, req.language))],
                "scrubbed_text": scrubbed,
            })
        flagged = bool(pol.sensitive or pol.identity_hiding)
        resp = AnalyzeResponse(
            mode="deterministic",
            category_id=pol.category_id,
            category_label=pol.category_label,
            department_id=pol.department_id,
            urgency=pol.default_priority.value,
            privacy_mode="MASKED_RELAY" if flagged else "ANONYMOUS",
            human_review=flagged,
            sensitive=pol.sensitive,
            identity_hiding=pol.identity_hiding,
            broad_location_taluka=extract_taluka(scrubbed),
            questions=[],
            scrubbed_text=scrubbed,
            audit=None,
        )

    _analyze_cache.set(key, resp)
    return resp


__all__ = ["router"]
