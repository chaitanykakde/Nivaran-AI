"""Stable lifecycle enums and backward-compatible V1 master constants.

CategoryCode/DepartmentCode and their sets retain their published V1 vocabulary.
API/event models use the policy-aware CategoryId/DepartmentId string types in
policy.py. D020 remains the routing fallback; lifecycle strings are unchanged.
"""

from __future__ import annotations

from enum import StrEnum

# --- Master code enums (mirror the CSV/DB masters) -------------------------

#: Legacy V1 constants. Live-policy wire models use policy.CategoryId instead.
CategoryCode = StrEnum(
    "CategoryCode", {f"C{i:03d}": f"C{i:03d}" for i in range(1, 31)}
)

#: Legacy V1 constants. Live-policy wire models use policy.DepartmentId instead.
DepartmentCode = StrEnum(
    "DepartmentCode", {f"D{i:03d}": f"D{i:03d}" for i in range(1, 21)}
)

#: Routing fallback department when no confident mapping exists.
FALLBACK_DEPARTMENT_CODE: DepartmentCode = DepartmentCode["D020"]

CATEGORY_CODES: frozenset[str] = frozenset(c.value for c in CategoryCode)
DEPARTMENT_CODES: frozenset[str] = frozenset(d.value for d in DepartmentCode)


# --- Channel / transport --------------------------------------------------


class Channel(StrEnum):
    """Transport supplied by the client/adapter; never a citizen question."""

    WEB = "WEB"
    APP = "APP"
    WHATSAPP = "WHATSAPP"
    EMAIL = "EMAIL"
    TELEGRAM = "TELEGRAM"
    MCP = "MCP"
    VOICE = "VOICE"


class TranscriptSource(StrEnum):
    """Who produced ``text``. Web/App use client-side Deepgram (zero server audio)."""

    CLIENT_STT = "client_stt"
    SERVER_STT = "server_stt"  # reserved for a future WhatsApp server-STT hook


class GeoSource(StrEnum):
    EXIF = "exif"
    GPS = "gps"
    MANUAL_LANDMARK = "manual_landmark"


# --- Lifecycle state machines --------------------------------------------


class DraftStatus(StrEnum):
    """Ephemeral intake-draft state (24h TTL)."""

    DRAFT = "DRAFT"
    NEEDS_INFO = "NEEDS_INFO"
    AWAITING_CONFIRM = "AWAITING_CONFIRM"
    SUBMITTED = "SUBMITTED"
    EXPIRED = "EXPIRED"
    EXPIRED_TEST = "EXPIRED_TEST"


class GrievanceStatus(StrEnum):
    """Committed grievance state after #GRV creation."""

    SUBMITTED = "SUBMITTED"
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    WAITING_ON_DEPT = "WAITING_ON_DEPT"
    PARTIALLY_RESOLVED = "PARTIALLY_RESOLVED"
    RESOLVED = "RESOLVED"
    RESOLVED_PENDING_ACK = "RESOLVED_PENDING_ACK"
    DISPUTED = "DISPUTED"
    REOPENED = "REOPENED"
    CLOSED = "CLOSED"


class PrivacyMode(StrEnum):
    """Resolved privacy posture. Sensitive/identity-hiding categories force
    MASKED_RELAY regardless of login state (see privacy rule hierarchy)."""

    ANONYMOUS = "ANONYMOUS"
    MASKED_RELAY = "MASKED_RELAY"
    IDENTIFIED = "IDENTIFIED"


class Urgency(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class FeedbackDecision(StrEnum):
    CONFIRM = "CONFIRM"
    DISPUTE = "DISPUTE"


__all__ = [
    "CategoryCode",
    "DepartmentCode",
    "FALLBACK_DEPARTMENT_CODE",
    "CATEGORY_CODES",
    "DEPARTMENT_CODES",
    "Channel",
    "TranscriptSource",
    "GeoSource",
    "DraftStatus",
    "GrievanceStatus",
    "PrivacyMode",
    "Urgency",
    "FeedbackDecision",
]
