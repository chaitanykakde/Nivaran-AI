"""Deterministic PII scrubber. Same rules as the intake API."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
_PHONE = re.compile(r"(?:\+?91[\-\s]?)?\b[6-9]\d{9}\b")
_ADDRESS = re.compile(
    r"(?i)\b(?:flat|house|h\.?\s?no\.?|door\s?no\.?|plot|room|quarter|ward)\b"
    r"[^,.\n]{0,24}"
)

_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (_EMAIL, "[ID_REF]", "email"),
    (_PAN, "[ID_REF]", "pan"),
    (_AADHAAR, "[ID_REF]", "aadhaar"),
    (_PHONE, "[PHONE]", "phone"),
    (_ADDRESS, "[ADDR_REF]", "address"),
]


@dataclass
class ScrubResult:
    scrubbed_text: str
    redactions: dict[str, int] = field(default_factory=dict)

    @property
    def redaction_count(self) -> int:
        return sum(self.redactions.values())


def scrub(text: str | None) -> ScrubResult:
    if not text:
        return ScrubResult(scrubbed_text=text or "", redactions={})
    out = text
    counts: dict[str, int] = {}
    for pattern, placeholder, label in _RULES:
        matches = pattern.findall(out)
        if matches:
            counts[label] = counts.get(label, 0) + len(matches)
            out = pattern.sub(placeholder, out)
    return ScrubResult(scrubbed_text=out, redactions=counts)


def scrub_text(text: str | None) -> str:
    return scrub(text).scrubbed_text
