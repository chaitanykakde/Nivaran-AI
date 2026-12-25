"""Bounded single-pass AI_LANE drafter. One-way escalation only."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DraftResult:
    lane: str
    reason_code: str
    draft_note: str
    confidence: float


def draft_once(*, complaint_text: str, precedent_count: int, auto_resolution_allowed: bool) -> DraftResult:
    """Deterministic bounded draft. No tool loop, no bounce-back."""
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
