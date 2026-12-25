"""Bounded single-pass AI_LANE drafter. One-way escalation only. Never closes."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass


CONFIDENCE_FLOOR = float(os.environ.get("AI_LANE_CONFIDENCE_FLOOR", "0.70"))
DRAFT_TIMEOUT = float(os.environ.get("AI_LANE_TIMEOUT_SECONDS", "8"))


@dataclass(frozen=True)
class DraftResult:
    lane: str
    reason_code: str
    draft_note: str
    confidence: float


def _stub(*, complaint_text: str, precedent_count: int, auto_resolution_allowed: bool) -> DraftResult:
    text = (complaint_text or "").strip()
    if not auto_resolution_allowed:
        return DraftResult("HUMAN_QUEUE", "AUTO_RESOLUTION_DISALLOWED", "", 0.0)
    if len(text) < 24 or precedent_count == 0:
        return DraftResult(
            "HUMAN_QUEUE",
            "LOW_CONFIDENCE",
            "Insufficient evidence for auto-draft; escalate with notes.",
            0.2,
        )
    if any(token in text.lower() for token in ("photo", "proof", "inspect", "site visit")):
        return DraftResult(
            "HUMAN_QUEUE",
            "PROOF_REQUIRED",
            "Field proof required before closure.",
            0.4,
        )
    return DraftResult(
        "AI_LANE",
        "ELIGIBLE_AUTO",
        "Bounded draft: acknowledge receipt and request department action.",
        0.8,
    )


def _gemini_draft(*, complaint_text: str, precedent_count: int) -> DraftResult:
    import httpx

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return DraftResult("HUMAN_QUEUE", "LLM_UNAVAILABLE", "Drafter key missing.", 0.0)
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    prompt = (
        "You draft a municipal grievance acknowledgement. Never close or resolve the ticket. "
        "Return JSON only with keys: draft_note (short PII-free sentence), "
        "confidence (0..1), proof_required (boolean), ambiguous (boolean).\n"
        f"precedent_count={precedent_count}\n"
        f"complaint:\n{(complaint_text or '')[:1500]}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        resp = httpx.post(
            url,
            headers={"x-goog-api-key": api_key, "content-type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=DRAFT_TIMEOUT,
        )
        resp.raise_for_status()
        raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        start, end = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[start : end + 1])
    except Exception:
        return DraftResult("HUMAN_QUEUE", "LLM_TIMEOUT", "Drafter timed out or failed.", 0.0)
    confidence = float(data.get("confidence") or 0.0)
    note = str(data.get("draft_note") or "").strip()[:500]
    if data.get("proof_required"):
        return DraftResult("HUMAN_QUEUE", "PROOF_REQUIRED", note or "Field proof required.", confidence)
    if data.get("ambiguous") or confidence < CONFIDENCE_FLOOR or not note:
        return DraftResult("HUMAN_QUEUE", "LOW_CONFIDENCE", note or "Low confidence draft.", confidence)
    return DraftResult("AI_LANE", "ELIGIBLE_AUTO", note, confidence)


def draft_once(*, complaint_text: str, precedent_count: int, auto_resolution_allowed: bool) -> DraftResult:
    """Deterministic gate first, then one bounded model pass. Never resolves."""
    gated = _stub(
        complaint_text=complaint_text,
        precedent_count=precedent_count,
        auto_resolution_allowed=auto_resolution_allowed,
    )
    if gated.lane != "AI_LANE":
        return gated
    if os.environ.get("LLM_PROVIDER", "mock").strip().lower() != "gemini":
        return gated
    return _gemini_draft(complaint_text=complaint_text, precedent_count=precedent_count)
