"""Deterministic intake intent gate. Runs before category classification."""

from __future__ import annotations

import re
from typing import Literal

Intent = Literal["NEW_GRIEVANCE", "RESOLUTION_FEEDBACK", "STATUS_INQUIRY", "OTHER"]

_RESOLUTION = re.compile(
    r"(water\s+(?:supply\s+)?(?:is\s+|has\s+been\s+)?restored|supply\s+is\s+back|"
    r"fixed\s+now|resolved|working\s+again|issue\s+is\s+fixed|"
    r"पानी\s+आ\s+गया|पाणी\s+आले|दुरुस्त\s+झाले|समस्या\s+ठीक)",
    re.IGNORECASE,
)
_NEW_FAULT = re.compile(
    r"(leak|leaking|burst|not\s+coming|no\s+(?:municipal\s+)?water|taps?\s+are\s+dry|"
    r"not\s+working|broken|overflow|blocked|garbage|pothole|hazard|"
    r"गळती|पाणी\s+नाही|पानी\s+नहीं|खराब)",
    re.IGNORECASE,
)
_STATUS = re.compile(
    r"(status\s+of|track(?:ing)?\s+(?:my\s+)?(?:complaint|grievance)|"
    r"where\s+is\s+my|receipt|GRV-\d{4}-\d{6}|#GRV)",
    re.IGNORECASE,
)
_FILE_ANYWAY = re.compile(
    r"(just\s+file\s+it|submit\s+anyway|file\s+anyway|submit\s+without|"
    r"i\s+don'?t\s+know|do\s+not\s+know|no\s+idea|पता\s+नहीं|माहित\s+नाही|"
    r"please\s+submit)",
    re.IGNORECASE,
)


def detect_intent(text: str | None) -> Intent:
    raw = text or ""
    if _STATUS.search(raw) and not _NEW_FAULT.search(raw):
        return "STATUS_INQUIRY"
    if _RESOLUTION.search(raw) and not _NEW_FAULT.search(raw):
        return "RESOLUTION_FEEDBACK"
    if raw.strip():
        return "NEW_GRIEVANCE"
    return "OTHER"


def wants_file_anyway(text: str | None) -> bool:
    return bool(_FILE_ANYWAY.search(text or ""))


def has_new_fault(text: str | None) -> bool:
    return bool(_NEW_FAULT.search(text or ""))


__all__ = ["Intent", "detect_intent", "wants_file_anyway", "has_new_fault"]
