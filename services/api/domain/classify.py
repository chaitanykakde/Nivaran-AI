"""Deterministic Part 1 classifier + policy lookup.

Part 1 has NO LLM: this is a fixed keyword rule engine that maps scrubbed text
to a category/department and reads policy flags (sensitive / identity_hiding).
At DB integration this is replaced by a lookup against ``category_master``;
the shape (code, label, department, flags) is identical so the swap is clean.
"""

from __future__ import annotations

from dataclasses import dataclass

from nivaran_contracts import FALLBACK_DEPARTMENT_CODE, Urgency


@dataclass(frozen=True)
class CategoryPolicy:
    category_id: str
    category_label: str
    department_id: str
    default_priority: Urgency = Urgency.MEDIUM
    sensitive: bool = False
    identity_hiding: bool = False


# Keyword -> policy. First matching keyword wins (ordered). Codes/labels are a
# Part 1 local heuristic; category_master is the source of truth at integration.
_RULES: list[tuple[tuple[str, ...], CategoryPolicy]] = [
    (("water", "pipe", "leak", "supply", "tap"),
     CategoryPolicy("C004", "Water Supply", "D003", Urgency.HIGH)),
    (("garbage", "waste", "trash", "sanitation", "dump"),
     CategoryPolicy("C001", "Sanitation & Waste", "D001")),
    (("road", "pothole", "street", "footpath"),
     CategoryPolicy("C002", "Roads & Infrastructure", "D002")),
    (("streetlight", "light", "lamp"),
     CategoryPolicy("C003", "Street Lighting", "D002")),
    (("electric", "power", "outage", "transformer"),
     CategoryPolicy("C005", "Electricity", "D004", Urgency.HIGH)),
    (("drain", "sewage", "sewer", "flood"),
     CategoryPolicy("C006", "Drainage & Sewage", "D003", Urgency.HIGH)),
    (("corrupt", "bribe", "whistle"),
     CategoryPolicy("C020", "Corruption / Whistleblower", "D010",
                    Urgency.HIGH, sensitive=True, identity_hiding=True)),
    (("harass", "abuse", "violence", "threat"),
     CategoryPolicy("C021", "Safety & Harassment", "D011",
                    Urgency.CRITICAL, sensitive=True, identity_hiding=True)),
]

# Default when nothing matches: routed to the fallback department (D020).
_DEFAULT = CategoryPolicy("C030", "General / Unclassified", str(FALLBACK_DEPARTMENT_CODE))

# Naive taluka recognizer (Part 1 stand-in for geo/EXIF boundary lookup).
_KNOWN_TALUKAS = (
    "paithan", "aurangabad", "gangapur", "vaijapur", "sillod",
    "kannad", "phulambri", "khuldabad", "soegaon",
)


@dataclass(frozen=True)
class ClassifyResult:
    policy: CategoryPolicy


def classify(scrubbed_text: str | None) -> CategoryPolicy:
    text = (scrubbed_text or "").lower()
    for keywords, policy in _RULES:
        if any(k in text for k in keywords):
            return policy
    return _DEFAULT


def extract_taluka(text: str | None) -> str | None:
    low = (text or "").lower()
    for taluka in _KNOWN_TALUKAS:
        if taluka in low:
            return taluka.title()
    return None


def match_taluka(text: str | None, talukas) -> str | None:
    """Match against an explicit CLOSED taluka list (the catalog's list).

    Used to unify the API and the intake agent on the exact same valid talukas.
    Case-insensitive substring match; returns the catalog's canonical spelling.
    """
    low = (text or "").lower()
    for t in talukas:
        if t and t.lower() in low:
            return t
    return None


__all__ = ["CategoryPolicy", "ClassifyResult", "classify", "extract_taluka"]
