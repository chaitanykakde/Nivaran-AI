"""Component 3 deterministic routing gate."""

from enrichment_path import ensure_paths  # noqa: F401

from routing_policy import PolicyDecision, evaluate
from nivaran_catalog.provider import CatalogProvider

__all__ = ["PolicyDecision", "evaluate", "CatalogProvider"]
