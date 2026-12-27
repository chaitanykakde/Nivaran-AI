"""Typed LangGraph state for the single intake agent (thread_id = draft_id)."""

from __future__ import annotations

from typing import Any, TypedDict


class IntakeState(TypedDict, total=False):
    # identity / transport
    draft_id: str
    channel: str
    language_code: str | None
    # input (already PII-scrubbed before graph entry)
    scrubbed_text: str
    photo_refs: list[dict[str, Any]]
    geo_metadata: dict[str, Any] | None
    # inferred slots
    extracted_slots: dict[str, Any]
    # loop control
    pending_questions: list[str]
    clarification_round: int
    status: str  # DRAFT | NEEDS_INFO | AWAITING_CONFIRM | SUBMITTED
    # policy + observability
    policy_locks: dict[str, Any]
    confidence: float
    audit_payload: dict[str, Any]
    trace_url: str | None


__all__ = ["IntakeState"]
