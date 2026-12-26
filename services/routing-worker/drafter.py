"""Bounded single-pass AI_LANE drafter. One-way escalation only. Never closes."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass


CONFIDENCE_FLOOR = float(os.environ.get("AI_LANE_CONFIDENCE_FLOOR", "0.70"))
DRAFT_TIMEOUT = float(os.environ.get("AI_LANE_TIMEOUT_SECONDS", "8"))
_PROOF_TEXT = re.compile(
    r"\b(photo|photograph|proof|document|site inspection|site visit|inspect(?:ion)?|field verification)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DraftResult:
    lane: str
    reason_code: str
    draft_note: str
    confidence: float


def proof_required_deterministic(
    *,
    complaint_text: str,
    category_proof_required: bool = False,
    attachment_invalid: bool = False,
) -> bool:
    """PROOF_REQUIRED fires only on catalog policy, explicit text, or attachment checks."""
    if category_proof_required or attachment_invalid:
        return True
    return bool(_PROOF_TEXT.search(complaint_text or ""))


def _stub(*, complaint_text: str, precedent_count: int, auto_resolution_allowed: bool, require_precedent: bool = True) -> DraftResult:
    text = (complaint_text or "").strip()
    if not auto_resolution_allowed:
        return DraftResult("HUMAN_QUEUE", "AUTO_RESOLUTION_DISALLOWED", "", 0.0)
    if proof_required_deterministic(complaint_text=text):
        return DraftResult(
            "HUMAN_QUEUE",
            "PROOF_REQUIRED",
            "Field proof required before closure.",
            0.4,
        )
    if len(text) < 24 or (require_precedent and precedent_count == 0):
        return DraftResult(
            "HUMAN_QUEUE",
            "LOW_CONFIDENCE",
            "Insufficient evidence for auto-draft; escalate with notes.",
            0.2,
        )
    return DraftResult(
        "AI_LANE",
        "ELIGIBLE_AUTO",
        "Bounded draft: acknowledge receipt and request department action.",
        0.8,
    )


def _llm_draft(*, complaint_text: str, precedent_count: int) -> DraftResult:
    from nivaran_catalog.deepseek_client import deepseek_api_keys
    from nivaran_catalog.gemini_failover import gemini_api_keys
    from nivaran_catalog.llm_complete import complete_json_text

    if not deepseek_api_keys() and not gemini_api_keys():
        return DraftResult("HUMAN_QUEUE", "LLM_UNAVAILABLE", "Drafter key missing.", 0.0)
    prompt = (
        "You draft a municipal grievance acknowledgement. Never close or resolve the ticket. "
        "Return JSON only with keys: draft_note (short PII-free sentence), "
        "confidence (0..1), proof_required (boolean), ambiguous (boolean).\n"
        f"precedent_count={precedent_count}\n"
        f"complaint:\n{(complaint_text or '')[:1500]}"
    )
    try:
        raw, _model = complete_json_text(prompt, timeout=DRAFT_TIMEOUT)
        start, end = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[start : end + 1])
    except Exception:
        return DraftResult("HUMAN_QUEUE", "LLM_TIMEOUT", "Drafter timed out or failed.", 0.0)
    confidence = float(data.get("confidence") or 0.0)
    note = str(data.get("draft_note") or "").strip()[:500]
    # LLM proof_required is advisory only. Deterministic gate already ran in draft_once.
    if data.get("ambiguous") or confidence < CONFIDENCE_FLOOR or not note:
        return DraftResult("HUMAN_QUEUE", "LOW_CONFIDENCE", note or "Low confidence draft.", confidence)
    return DraftResult("AI_LANE", "ELIGIBLE_AUTO", note, confidence)


def draft_once(
    *,
    complaint_text: str,
    precedent_count: int,
    auto_resolution_allowed: bool,
    category_proof_required: bool = False,
    attachment_invalid: bool = False,
) -> DraftResult:
    """Deterministic gate first, then one bounded model pass. Never resolves."""
    if proof_required_deterministic(
        complaint_text=complaint_text,
        category_proof_required=category_proof_required,
        attachment_invalid=attachment_invalid,
    ):
        return DraftResult("HUMAN_QUEUE", "PROOF_REQUIRED", "Field proof required before closure.", 0.4)
    provider = os.environ.get("LLM_PROVIDER", "mock").strip().lower()
    # Rule-based dispatch follows a category playbook. No precedent is needed
    # to request department work; the department and citizen still confirm it.
    gated = _stub(
        complaint_text=complaint_text,
        precedent_count=precedent_count,
        auto_resolution_allowed=auto_resolution_allowed,
        require_precedent=provider != "rules",
    )
    if gated.lane != "AI_LANE":
        return gated
    if provider not in {"deepseek", "gemini", "openai_compat"}:
        return gated
    return _llm_draft(complaint_text=complaint_text, precedent_count=precedent_count)
