"""Upgrade-only life-safety tripwire. Never downgrades a sensitive case."""

from __future__ import annotations

import re

SENSITIVE_IDS = ("C010", "C017", "C018", "C026", "C030")

_TRIPWIRES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "C017",
        re.compile(
            r"(harass|molest|stalk|eve[\s-]?teas|women'?s?\s+safety|woman\s+safety|"
            r"domestic\s+violence|छेड|छळ|विनयभंग|उत्पीडन|उत्पीड़न|अत्याचार)",
            re.IGNORECASE,
        ),
    ),
    (
        "C018",
        re.compile(
            r"(child\s+(?:safety|abuse|protection|labour|labor)|kidnap|minor\s+abuse|"
            r"बाल\s*सुरक्षा|बालमजुरी|बाल\s*शोषण)",
            re.IGNORECASE,
        ),
    ),
    (
        "C010",
        re.compile(
            r"(exposed\s+wire|live\s+wire|electric(?:al)?\s+(?:wire|hazard|shock)|"
            r"bare\s+wire|open\s+wire|hanging\s+wire|electrocut|"
            r"उघडी\s+वीज|वीज\s+तार|करंट|बिजली\s+का\s+तार|विजेचा\s+धक्का)",
            re.IGNORECASE,
        ),
    ),
    (
        "C026",
        re.compile(
            r"(threat(?:en)?|weapon|gunpoint|bomb|riot|assault|attacked|"
            r"danger\s+to\s+life|public\s+safety|धमकी|हल्ला|हमला|मारहाण|"
            r"सार्वजनिक\s+सुरक्षा|खतरा)",
            re.IGNORECASE,
        ),
    ),
    (
        "C030",
        re.compile(
            r"(confidential\s+medical|medical\s+privacy|hiv\s+(?:positive|status)|"
            r"mental\s+health|गोपनीय\s+वैद्यकीय|गोपनीय\s+चिकित्सा)",
            re.IGNORECASE,
        ),
    ),
)


def tripwire_category(text: str | None) -> str | None:
    """Return the first sensitive category explicitly present in scrubbed text."""
    raw = text or ""
    for category_id, pattern in _TRIPWIRES:
        if pattern.search(raw):
            return category_id
    return None


def upgrade_category(proposed: str | None, text: str | None) -> tuple[str | None, bool]:
    """If the tripwire fires, force the sensitive category. Never downgrade."""
    tripped = tripwire_category(text)
    if tripped:
        return tripped, proposed != tripped
    if proposed in SENSITIVE_IDS:
        return proposed, False
    return proposed, False


__all__ = ["SENSITIVE_IDS", "tripwire_category", "upgrade_category"]
