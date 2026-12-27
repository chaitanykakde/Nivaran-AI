"""In-process record dataclasses mirroring the Part 1 DB rows.

These back the offline InMemoryRepository. The authoritative column definitions
live in packages/seed-data/sql; a Postgres-backed repository is a later pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from nivaran_contracts import (
    DraftStatus,
    GrievanceStatus,
    PrivacyMode,
    Urgency,
)


@dataclass
class DraftRecord:
    draft_id: str
    channel: str
    idempotency_key: str
    status: DraftStatus = DraftStatus.DRAFT
    stream_token_hash: str | None = None
    loop_round: int = 0
    language_code: str = "en"
    category_id: str | None = None
    category_label: str | None = None
    responsible_department_id: str | None = None
    broad_location_taluka: str | None = None
    broad_location_locality: str | None = None
    address: str | None = None
    nearby_landmark: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    location_source: str | None = None
    urgency: Urgency = Urgency.MEDIUM
    privacy_mode: PrivacyMode = PrivacyMode.ANONYMOUS
    anon_relay_token: str | None = None
    sensitive: bool = False
    identity_hiding: bool = False
    scrubbed_summary: str | None = None
    scrubbed_text: str | None = None
    pending_questions: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    #: True once the taluka clarification has been asked — it is asked AT MOST ONCE
    #: per session (after that the draft advances with whatever location it has).
    taluka_prompted: bool = False
    location_prompted: bool = False
    images_prompted: bool = False
    images_skipped: bool = False
    clarification_attempts: dict = field(default_factory=dict)
    detected_language: str = "en"
    intake_confidence: str = "MEDIUM"
    location_confidence: str | None = None
    needs_location_triage: bool = False
    intent: str = "NEW_GRIEVANCE"
    is_compound: bool = False
    secondary_category_ids: list[str] = field(default_factory=list)
    joint_work_order: bool = False
    taluka_id: str | None = None
    fallback_reason: str | None = None
    #: Set when a logged-in citizen opens the session; copied onto the grievance
    #: at confirm. Anonymous sessions leave it None.
    citizen_id: str | None = None
    ext_metadata: dict = field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    expires_at: datetime | None = None


@dataclass
class GrievanceRecord:
    grievance_id: str
    draft_id: str
    category_id: str
    responsible_department_id: str
    category_label: str | None = None
    broad_location_taluka: str | None = None
    broad_location_locality: str | None = None
    address: str | None = None
    nearby_landmark: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    location_source: str | None = None
    priority: Urgency = Urgency.MEDIUM
    privacy_mode: PrivacyMode = PrivacyMode.ANONYMOUS
    anon_relay_token: str | None = None
    sensitive: bool = False
    identity_hiding: bool = False
    scrubbed_summary: str | None = None
    status: GrievanceStatus = GrievanceStatus.SUBMITTED
    langfuse_trace_url: str | None = None  # Part 2 (nullable/unused in Part 1)
    submitted_at: datetime | None = None
    updated_at: datetime | None = None
    detected_language: str | None = None
    intake_confidence: str | None = None
    location_confidence: str | None = None
    needs_location_triage: bool = False
    is_compound: bool = False
    secondary_category_ids: list[str] = field(default_factory=list)
    joint_work_order: bool = False
    taluka_id: str | None = None
    #: Nullable owner link (registered citizen). None for anonymous submissions,
    #: which stay reachable by the tracking number (grievance_id + receipt_token).
    citizen_id: str | None = None
    dispute_count: int = 0
    resolution_text: str | None = None
    routing_lane: str | None = None
    solver_path: str | None = None
    incident_code: str | None = None
    routing_reason_code: str | None = None
    sla_due_at: datetime | None = None
    resolved_at: datetime | None = None
    ext_metadata: dict = field(default_factory=dict)


@dataclass
class AttachmentRecord:
    id: str
    draft_id: str | None
    grievance_id: str | None
    storage_key: str
    mime_type: str
    size_bytes: int
    uploaded_at: datetime | None = None
    kind: str = "citizen"
    uploaded_by: str | None = None
    caption: str | None = None
    incident_id: str | None = None
    work_order_id: str | None = None


@dataclass
class ReceiptRecord:
    grievance_id: str
    token_hash: str
    created_at: datetime
    expires_at: datetime
    revoked: bool = False


@dataclass
class AuditRecord:
    actor: str
    action: str
    draft_id: str | None
    grievance_id: str | None
    scrubbed_input: str | None
    model_meta: dict
    created_at: datetime


__all__ = ["DraftRecord", "GrievanceRecord", "AttachmentRecord", "ReceiptRecord", "AuditRecord"]
