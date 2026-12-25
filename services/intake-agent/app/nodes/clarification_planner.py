"""Deterministic clarification planner (no LLM).

Computes missing required slots and emits AT MOST 2-3 grouped questions per turn.
Pauses at AWAITING_CONFIRM once complete or after the max clarification round (3).
"""

from __future__ import annotations

from typing import Any

MAX_CLARIFICATION_ROUNDS = 3
REQUIRED_SLOTS = ("broad_location_taluka", "broad_location_locality")

_QUESTION_BANK = {
    "broad_location_taluka": "Which taluka or nearby landmark is this about?",
    "broad_location_locality": "What is the exact place — the road, bus stand, apartment, area, or block?",
    "_context": "Roughly when did this start, and how urgent is it?",
}


def plan_clarification(state: dict[str, Any], *, max_rounds: int = MAX_CLARIFICATION_ROUNDS) -> dict[str, Any]:
    slots = state.get("extracted_slots", {})
    round_no = int(state.get("clarification_round", 0))

    missing = [s for s in REQUIRED_SLOTS if not slots.get(s)]

    questions: list[str] = [_QUESTION_BANK[s] for s in missing]
    if questions:
        questions.append(_QUESTION_BANK["_context"])  # grouped 2nd/3rd question
    questions = questions[:3]  # hard cap: never more than 3 per turn

    # Never skip location: confirm only when taluka and exact place are both filled.
    if not missing:
        status = "AWAITING_CONFIRM"
        questions = []
    else:
        status = "NEEDS_INFO"

    return {
        "pending_questions": questions,
        "status": status,
        "extracted_slots": {**slots, "missing_fields": missing},
    }


__all__ = ["plan_clarification", "MAX_CLARIFICATION_ROUNDS", "REQUIRED_SLOTS"]
