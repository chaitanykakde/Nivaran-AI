"""Deterministic PII scrubber (pre-LLM rule engine).

Runs fixed-order regex replacement so the SAME input always yields the SAME
output (no randomness, no model calls). Must run BEFORE any text enters an LLM
prompt, vector embedding, or observability trace.

Typed placeholders (per blueprint): [PHONE], [ID_REF], [ADDR_REF].
  - [PHONE]   : Indian mobile numbers (+91 / 10-digit)
  - [ID_REF]  : emails, Aadhaar (12-digit), PAN
  - [ADDR_REF]: house/flat/door/plot references
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Order matters: longer / more-specific identifiers are scrubbed before phone
# so a 12-digit Aadhaar is never partially matched as a 10-digit phone.
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
_PHONE = re.compile(r"(?:\+?91[\-\s]?)?\b[6-9]\d{9}\b")
_ADDRESS = re.compile(
    r"(?i)\b(?:flat|house|h\.?\s?no\.?|door\s?no\.?|plot|room|quarter|ward)\b"
    r"[^,.\n]{0,24}"
)

# (compiled pattern, placeholder, redaction label) applied in this exact order.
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
    #: counts per redaction type (e.g. {"phone": 1}); never contains raw values.
    redactions: dict[str, int] = field(default_factory=dict)

    @property
    def redaction_count(self) -> int:
        return sum(self.redactions.values())


def scrub(text: str | None) -> ScrubResult:
    """Return a ScrubResult with PII replaced by typed placeholders."""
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
    """Convenience: return only the scrubbed string."""
    return scrub(text).scrubbed_text


__all__ = ["ScrubResult", "scrub", "scrub_text"]
