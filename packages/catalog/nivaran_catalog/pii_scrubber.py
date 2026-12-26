"""Deterministic PII scrubber. Same rules as the intake API.

Runs before locality extraction, DB storage, LLM, embedding, or traces.
Placeholders: [PHONE], [EMAIL], [PAN], [AADHAAR], [ID], [ADDR_REF].
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
_PHONE = re.compile(r"(?:\+?91[\-\s]?)?\b[6-9]\d{9}\b")
_ADDRESS = re.compile(
    r"(?i)\b(?:flat|house|h\.?\s?no\.?|door\s?no\.?|plot|room|quarter|ward)\b"
    r"[^,.\n]{0,24}[^\s,.]*"
)
_GENERIC_ID = re.compile(
    r"(?i)(?P<cue>\b(?:my\s+id\s+is|id\s*(?:no\.?|number|#)?|roll(?:\s*no\.?)?|"
    r"card(?:\s*no\.?)?|ref(?:erence)?(?:\s*no\.?)?|case\s*no\.?|"
    r"licen[cs]e(?:\s*no\.?)?|passport(?:\s*no\.?)?|voter(?:\s*id)?|"
    r"account(?:\s*no\.?)?|consumer\s*no\.?|token(?:\s*no\.?)?)"
    r"|आईडी|पहचान(?:\s*संख्या)?|ग्राहक\s*(?:क्रमांक|संख्या)|"
    r"ओळख(?:पत्र)?(?:\s*क्रमांक)?|खाते\s*क्रमांक)"
    r"\s*[:#\-]?\s*(?P<val>[A-Za-z0-9][A-Za-z0-9\-\/]{3,})"
)
_CONTACT_BOILERPLATE = re.compile(
    r"(?i)(?:please\s+)?(?:call|contact|phone|whatsapp|ring)\s+(?:me\s+)?"
    r"(?:on|at)?\s*\[PHONE\]"
    r"|(?:my\s+)?id\s*(?:is|no\.?|number)?\s*\[ID\]"
    r"|\[(?:PHONE|ID|EMAIL|PAN|AADHAAR|ADDR_REF)\]"
)

_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (_EMAIL, "[EMAIL]", "email"),
    (_PAN, "[PAN]", "pan"),
    (_AADHAAR, "[AADHAAR]", "aadhaar"),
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
    id_matches = list(_GENERIC_ID.finditer(out))
    if id_matches:
        counts["generic_id"] = counts.get("generic_id", 0) + len(id_matches)
        out = _GENERIC_ID.sub(lambda m: f"{m.group('cue')} [ID]", out)
    return ScrubResult(scrubbed_text=out, redactions=counts)


def scrub_text(text: str | None) -> str:
    return scrub(text).scrubbed_text


def embedding_text(text: str | None) -> str:
    """Drop contact/PII boilerplate so embeddings compare the civic complaint."""
    cleaned = _CONTACT_BOILERPLATE.sub(" ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;")
    return cleaned or (text or "")


__all__ = ["ScrubResult", "scrub", "scrub_text", "embedding_text"]
