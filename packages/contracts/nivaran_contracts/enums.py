"""Canonical enumerations for Nivaran AI Part 1.

Values are fixed by the Part 1 System Design blueprint and MUST stay stable:
Part 2 workers, the database CHECK constraints, and the SQS handoff contract all
depend on these exact string values. Codes mirror the hot-swappable CSV masters
(``C001..C030`` categories, ``D001..D020`` departments with ``D020`` fallback).
"""

from __future__ import annotations

from enum import StrEnum

# --- Master code enums (mirror the CSV/DB masters) -------------------------

#: Grievance category codes C001..C030 (see grievance_category_master).
CategoryCode = StrEnum(
    "CategoryCode", {f"C{i:03d}": f"C{i:03d}" for i in range(1, 31)}
)

#: Department codes D001..D020 (see department_directory).
DepartmentCode = StrEnum(
    "DepartmentCode", {f"D{i:03d}": f"D{i:03d}" for i in range(1, 21)}
)

#: Routing fallback department when no confident mapping exists.
FALLBACK_DEPARTMENT_CODE: DepartmentCode = DepartmentCode["D020"]

CATEGORY_CODES: frozenset[str] = frozenset(c.value for c in CategoryCode)
DEPARTMENT_CODES: frozenset[str] = frozenset(d.value for d in DepartmentCode)


# --- Channel / transport --------------------------------------------------


class Channel(StrEnum):
    """Client surface the grievance arrived on (WhatsApp reserved for Part 2+)."""

    WEB = "WEB"
    APP = "APP"
    WHATSAPP = "WHATSAPP"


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
