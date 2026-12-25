"""LLM node: map scrubbed input (+ photo/taluka hints) to catalog-grounded slots.

The only node that calls the LLM. Output is validated and ID-locked against the
live catalog; an invalid/low-confidence category is left for the policy gate.
"""

from __future__ import annotations

from typing import Any

from llm_client import LLMClient, LLMError
from nivaran_catalog.category_canonicalize import canonical_category_id
from nivaran_catalog.talukas import scan_taluka
from schemas import LLMExtraction


def parse_and_evaluate(state: dict[str, Any], catalog, llm: LLMClient) -> dict[str, Any]:
    scrubbed = state.get("scrubbed_text", "")
    projection = catalog.projection()
    try:
        ext: LLMExtraction = llm.extract(scrubbed, projection)
        reasoning = ext.reasoning
    except LLMError as exc:
        # Deterministic safe fallback: unknown category, zero confidence.
        ext = LLMExtraction(category_id="__INVALID__", confidence=0.0, reasoning=f"llm_error:{exc}")
        reasoning = "llm_error"

    # Canonicalize first so tank-overflow paraphrases cannot split C003 vs C027.
    proposed = canonical_category_id(scrubbed, ext.category_id)
    # ID-lock: an unknown category is nulled so the policy gate applies D020.
    category = catalog.get_category(proposed) if proposed else None
    category_id = proposed if category is not None else None

    # ID-lock the taluka too (never trust a hallucinated location). Honor the LLM
    # first; if it returned none, deterministically scan the accumulated text so a
    # taluka named by the citizen (English OR Devanagari) is never missed/re-asked.
    allowed = catalog.list_talukas()
    taluka = ext.broad_location_taluka
    if taluka and taluka not in set(allowed):
        taluka = None
    if not taluka:
        taluka = scan_taluka(scrubbed, allowed=allowed)

    slots = {
        "category_id": category_id,
        "broad_location_taluka": taluka,
        "broad_location_locality": ext.broad_location_locality,
        "urgency": ext.urgency.value,
    }
    return {
        "extracted_slots": slots,
        "confidence": float(ext.confidence),
        "audit_payload": {**state.get("audit_payload", {}), "reasoning": reasoning},
    }


__all__ = ["parse_and_evaluate"]
