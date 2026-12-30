"""Closed catalog, policy locks, and deterministic PII scrubbing."""

from .category_canonicalize import canonical_category_id, is_tank_infrastructure_complaint
from .locks import (
    FALLBACK_DEPARTMENT_ID,
    LOCKED_CATEGORY_IDS,
    RAG_PUBLIC_STATUSES,
    is_policy_locked,
)
from .pii_scrubber import ScrubResult, embedding_text, scrub, scrub_text
from .provider import CatalogProvider, CategoryPolicy, DepartmentRecord, TalukaRecord
from .policy_evaluator import EvaluationContext, PolicyEvaluator, PolicyInputError
from .talukas import (
    TALUKA_DEVANAGARI_ALIASES,
    TALUKA_IDS,
    TALUKA_NAMES,
    scan_taluka,
    taluka_id_for_name,
    taluka_name_for_id,
)

__all__ = [
    "EvaluationContext",
    "PolicyEvaluator",
    "PolicyInputError",
    "FALLBACK_DEPARTMENT_ID",
    "LOCKED_CATEGORY_IDS",
    "RAG_PUBLIC_STATUSES",
    "is_policy_locked",
    "ScrubResult",
    "scrub",
    "scrub_text",
    "embedding_text",
    "CatalogProvider",
    "CategoryPolicy",
    "DepartmentRecord",
    "TalukaRecord",
    "TALUKA_IDS",
    "TALUKA_NAMES",
    "TALUKA_DEVANAGARI_ALIASES",
    "scan_taluka",
    "taluka_id_for_name",
    "taluka_name_for_id",
    "canonical_category_id",
    "is_tank_infrastructure_complaint",
]
