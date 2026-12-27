"""Deterministic PII scrubber. Canonical rules live in nivaran_catalog."""

from nivaran_catalog.pii_scrubber import ScrubResult, embedding_text, scrub, scrub_text

__all__ = ["ScrubResult", "scrub", "scrub_text", "embedding_text"]
