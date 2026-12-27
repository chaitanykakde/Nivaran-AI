"""LLM node: map scrubbed input (+ photo/taluka hints) to catalog-grounded slots.

The only node that calls the LLM. Output is validated and ID-locked against the
live catalog; an invalid/low-confidence category is left for the policy gate.
"""

from __future__ import annotations

from typing import Any

import re

from llm_client import LLMClient, LLMError
from nivaran_catalog.category_canonicalize import canonical_category_id
from nivaran_catalog.talukas import scan_taluka

from schemas import LLMExtraction

_UI_LOCATION_RE = re.compile(
    r"^(?P<place>.+?),\s*.+?\s+taluka,\s*.+?\s+district\s*$",
    re.IGNORECASE,
)
_PLACE_RE = re.compile(
    r"(?:near|beside|opposite|behind|next to)\s+(?:the\s+)?(.{3,60})",
    re.IGNORECASE,
)


def _scan_exact_place(text: str, taluka: str | None) -> str | None:
    if not text:
        return None
    raw = text.strip()
    # Accumulated replies are newline-joined; check the latest turn first.
    latest = raw.split("\n")[-1].strip()
    for candidate in (latest, raw):
        ui = _UI_LOCATION_RE.match(candidate)
        if ui:
            phrase = ui.group("place").strip(" ,")
            if phrase and scan_taluka(phrase) is None and len(phrase) >= 3:
                return phrase[:120]
        m = _PLACE_RE.search(candidate)
        if not m:
            continue
        phrase = re.split(r"[.\n]", m.group(1), maxsplit=1)[0].strip(" ,")
        if taluka:
            phrase = re.sub(rf"\b{re.escape(taluka)}\b", "", phrase, flags=re.IGNORECASE).strip(" ,")
        if phrase and scan_taluka(phrase) is None:
            return phrase[:120]
    return None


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

    locality = ext.broad_location_locality
    if not locality:
        locality = _scan_exact_place(scrubbed, taluka)

    slots = {
        "category_id": category_id,
        "broad_location_taluka": taluka,
        "broad_location_locality": locality,
        "urgency": ext.urgency.value,
    }
    return {
        "extracted_slots": slots,
        "confidence": float(ext.confidence),
        "audit_payload": {**state.get("audit_payload", {}), "reasoning": reasoning},
    }


__all__ = ["parse_and_evaluate"]
