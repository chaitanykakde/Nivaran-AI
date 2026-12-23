"""Deterministic policy gate (no LLM).

Enforces sensitive / identity_hiding / auto_resolution_allowed==False locks
(including C010, C017, C018, C026, C030), confidence-threshold human review
(< 0.85), D020 department fallback, and MASKED_RELAY + ANON-xxx privacy.
"""

from __future__ import annotations

from typing import Any

from nivaran_contracts import PrivacyMode, generate_blind_relay_alias

CONFIDENCE_THRESHOLD = 0.85
FALLBACK_DEPARTMENT_ID = "D020"


def policy_gate(state: dict[str, Any], catalog, *, is_authenticated: bool = False) -> dict[str, Any]:
    slots = dict(state.get("extracted_slots", {}))
    category_id = slots.get("category_id")

    # D020 fallback on invalid/ambiguous category routing.
    department_id = catalog.route_category(category_id) if category_id else FALLBACK_DEPARTMENT_ID
    slots["responsible_department_id"] = department_id

    category = catalog.get_category(category_id) if category_id else None
    sensitive = bool(category.sensitive) if category else False
    identity_hiding = bool(category.identity_hiding) if category else False
    auto_close_locked = catalog.auto_close_locked(category_id) if category_id else True

    confidence = float(state.get("confidence", 0.0))
    # Low confidence OR an unmapped category OR an auto-close lock -> human review.
    human_review = confidence < CONFIDENCE_THRESHOLD or category is None or auto_close_locked

    # Privacy rule hierarchy: sensitive/identity_hiding force MASKED_RELAY + ANON.
    if sensitive or identity_hiding:
        privacy_mode = PrivacyMode.MASKED_RELAY.value
        anon = generate_blind_relay_alias()
    elif is_authenticated:
        privacy_mode = PrivacyMode.IDENTIFIED.value
        anon = None
    else:
        privacy_mode = PrivacyMode.ANONYMOUS.value
        anon = None

    slots["privacy_mode"] = privacy_mode
    slots["anon_relay_token"] = anon

    locks = {
        "sensitive": sensitive,
        "identity_hiding": identity_hiding,
        "auto_resolution_allowed": (bool(category.auto_resolution_allowed) if category else False),
        "auto_close_locked": auto_close_locked,
        "human_review": human_review,
        "confidence": confidence,
        "department_fallback_used": department_id == FALLBACK_DEPARTMENT_ID,
    }
    return {"extracted_slots": slots, "policy_locks": locks}


__all__ = ["policy_gate", "CONFIDENCE_THRESHOLD"]
