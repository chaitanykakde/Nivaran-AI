"""Metadata-only evidence checks. Missing hashes cannot establish uniqueness."""
from collections.abc import Sequence
from datetime import datetime
from typing import TypedDict


class Evidence(TypedDict):
    image_sha256: str | None
    normalized_pixel_sha256: str | None
    uploaded_at: datetime


def reject_evidence(before: Sequence[Evidence], after: Sequence[Evidence], *,
                    requires_visual: bool, disputed_at: datetime | None) -> str | None:
    eligible = [photo for photo in after if disputed_at is None or photo["uploaded_at"] > disputed_at]
    if (requires_visual or disputed_at is not None) and not eligible:
        return "Upload an After-Repair photo taken for the current review."
    for field in ("image_sha256", "normalized_pixel_sha256"):
        originals = {photo[field] for photo in before if photo[field]}
        if any(photo[field] in originals for photo in eligible):
            return "The After-Repair photo matches a citizen Before photo."
    return None
