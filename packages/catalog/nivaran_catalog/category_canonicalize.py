"""Canonical category guards applied before #INC clustering.

Identical or paraphrased complaints must share one category_id. The known
failure mode is overhead water-tank overflow: intake may emit C003 (pipeline)
or C027 (localised flooding) for the same burst. Tank-infrastructure markers
win over generic flooding keywords.
"""

from __future__ import annotations

# Tank / overhead storage failures are water-supply incidents (C003 / D002),
# not disaster-management flooding (C027) and not tanker-delivery (C004).
_TANK_MARKERS: tuple[str, ...] = (
    "tank overflow",
    "tank overflowing",
    "tank valve",
    "tank burst",
    "tank leaking",
    "tank leakage",
    "overhead tank valve",
    "overhead water tank overflow",
    "पानी की टंकी",
    "ओवरहेड पानी की टंकी",
    "टंकी का वाल्व",
    "टंकी ओवरफ्लो",
    "टंकी फट",
    "पाण्याच्या टाकी",
    "पाण्याची टाकी",
    "टाकीचा व्हॉल्व्ह",
    "टाकी ओव्हरफ्लो",
    "टाकी फुट",
)

_TANKER_MARKERS: tuple[str, ...] = (
    "tanker",
    "water tanker",
    "टैंकर",
    "टँकर",
)


def is_tank_infrastructure_complaint(text: str | None) -> bool:
    low = (text or "").lower()
    if not low:
        return False
    if any(marker in low for marker in _TANK_MARKERS):
        return True
    # "tank" plus overflow/valve/burst/leak is tank infrastructure. A nearby
    # streetlight complaint may mention a municipal tank without those tokens.
    if "tank" in low and any(token in low for token in ("overflow", "valve", "burst", "leak")):
        if any(marker in low for marker in _TANKER_MARKERS) and "tank overflow" not in low:
            return False
        return True
    if ("टाकी" in low or "टंकी" in low) and any(token in low for token in ("ओव्हरफ्लो", "ओवरफ्लो", "overflow", "फट", "फुट")):
        return True
    return False


def canonical_category_id(text: str | None, proposed_id: str | None) -> str | None:
    """Return the canonical category_id for clustering and routing."""
    if is_tank_infrastructure_complaint(text):
        return "C003"
    return proposed_id


__all__ = [
    "canonical_category_id",
    "is_tank_infrastructure_complaint",
]
