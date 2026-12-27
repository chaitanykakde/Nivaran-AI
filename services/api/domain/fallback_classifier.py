"""Deterministic intake fallback used when the LLM is unavailable.

Keyword rules live here so the live path can treat the LLM as the primary
reasoner while tests and circuit-breaker recovery stay offline and explainable.
"""

from domain.classify import (  # noqa: F401
    CategoryPolicy,
    KNOWN_TALUKAS,
    LOW_CONFIDENCE_CATEGORIES,
    classify,
    classify_all,
    compound_from_hits,
    extract_exact_place,
    extract_locality,
    extract_taluka,
    match_taluka,
    policy_for,
    road_damage_mentioned,
    secondary_supported,
)

__all__ = [
    "CategoryPolicy",
    "KNOWN_TALUKAS",
    "LOW_CONFIDENCE_CATEGORIES",
    "classify",
    "classify_all",
    "compound_from_hits",
    "extract_exact_place",
    "extract_locality",
    "extract_taluka",
    "match_taluka",
    "policy_for",
    "road_damage_mentioned",
    "secondary_supported",
]
