"""FastAPI request/response contracts for the Part 1 intake lifecycle.

Mirrors the blueprint's DraftSessionResponse and ConfirmCommitResponse. All
citizen-facing fields are PII-scrubbed; system IDs are inferred, never entered.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from .notices import VerifiedNotice

from pydantic import BaseModel, ConfigDict, Field, model_serializer

from .enums import (
    Channel,
    DraftStatus,
    FeedbackDecision,
    GrievanceStatus,
    PrivacyMode,
    TranscriptSource,
    Urgency,
)
from .policy import (
    CategoryId, DepartmentId, PolicyAnswer, PolicyFieldDefinition, PolicyFieldError,
    PolicyFieldId, PolicyVersion,
)


# --- Draft card (editable summary shown to the citizen) -------------------


class DraftCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: CategoryId | None = None
    category_label: str | None = None
    responsible_department_id: DepartmentId | None = None
    broad_location_taluka: str | None = None
    broad_location_locality: str | None = None
    address: str | None = None
    address_from_gps: bool = False
    nearby_landmark: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    location_source: str | None = None
    urgency: Urgency = Urgency.MEDIUM
    privacy_mode: PrivacyMode = PrivacyMode.ANONYMOUS
    anon_relay_token: str | None = None  # ANON-xxx when masked/sensitive
    scrubbed_summary: str | None = None
    detected_language: str | None = None
    intake_confidence: str | None = None
    location_confidence: str | None = None
    is_compound: bool = False
    secondary_category_ids: list[CategoryId] = Field(default_factory=list)


# --- /start, /reply, /edit requests ---------------------------------------


class StartSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_access_token: str | None = Field(default=None,min_length=43,max_length=128,pattern=r"^[A-Za-z0-9_-]+$")
    channel: Channel
    message_id: str = Field(..., description="Client message id for idempotency.")
    text: str
    transcript_source: TranscriptSource = TranscriptSource.CLIENT_STT
    language_code: str | None = None
    privacy_requested: bool = False
    is_authenticated: bool = False


class ReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: str = Field(..., description="Client message id for idempotency.")
    text: str


class EditRequest(BaseModel):
    """Citizen edits to the draft card before confirming."""

    model_config = ConfigDict(extra="forbid")

    category_id: CategoryId | None = None
    broad_location_locality: str | None = None
    broad_location_taluka: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=160)
    nearby_landmark: str | None = Field(default=None, max_length=160)
    confirm_suggested_location: bool = False
    urgency: Urgency | None = None
    privacy_requested: bool = False
    scrubbed_summary: str | None = None


class PolicyAnswersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_answers: dict[PolicyFieldId, PolicyAnswer | None]
    policy_version: PolicyVersion | None = None
    receipt_token: str | None = None


# --- Responses ------------------------------------------------------------


class _PolicyResponse(BaseModel):
    """Keep legacy JSON shapes until a policy-aware reader supplies metadata."""

    policy_version: PolicyVersion | None = None

    @model_serializer(mode="wrap")
    def serialize_policy_metadata(self, handler):
        data = handler(self)
        if self.policy_version is None:
            data.pop("policy_version", None)
            for key in ("field_definitions", "policy_answers", "field_errors"):
                if key in data and not data[key]:
                    data.pop(key)
        return data


class DraftSessionResponse(_PolicyResponse):
    """Returned on /start, /reply, /edit (and future SSE events)."""

    model_config = ConfigDict(extra="forbid")

    draft_id: str
    status: DraftStatus
    loop_round: int = Field(default=0, ge=0, le=3)
    stream_token: str | None = Field(
        default=None, description="Raw token returned ONLY on /start; client stores in memory."
    )
    draft_card: DraftCard = Field(default_factory=DraftCard)
    google_address_suggestion: str | None = None
    questions: list[str] = Field(default_factory=list, description="2-3 grouped questions when NEEDS_INFO.")
    missing_required_fields: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None
    detected_language: str | None = None
    intake_confidence: str | None = None
    location_confidence: str | None = None
    privacy_mode: PrivacyMode | None = None
    needs_location_triage: bool = False
    is_compound: bool = False
    intent: str | None = None
    citizen_message: str | None = None
    fallback_reason: str | None = None
    langfuse_trace_url: str | None = None
    ui_actions: list[dict] = Field(default_factory=list)
    attachments: list[dict] = Field(default_factory=list)
    receipt: ConfirmCommitResponse | None = None
    # Optional until the versioned policy engine supplies these values.
    reminders: list[str] = Field(default_factory=list)
    field_definitions: list[PolicyFieldDefinition] = Field(default_factory=list)
    policy_answers: dict[PolicyFieldId, PolicyAnswer] = Field(default_factory=dict)
    field_errors: list[PolicyFieldError] = Field(default_factory=list)


class ConfirmCommitResponse(_PolicyResponse):
    """Returned ONLY when the citizen confirms the draft."""

    model_config = ConfigDict(extra="forbid")

    grievance_id: str = Field(..., description="Human-readable ticket, e.g. GRV-2026-000104.")
    status: GrievanceStatus = GrievanceStatus.SUBMITTED
    receipt_token: str = Field(..., description="Shown ONCE; needed for guest Confirm/Dispute.")
    langfuse_trace_url: str | None = None
    submitted_at: datetime
    privacy_mode: PrivacyMode | None = None
    detected_language: str | None = None
    intake_confidence: str | None = None
    location_confidence: str | None = None
    citizen_message: str | None = None
    needs_location_triage: bool = False
    is_compound: bool = False
    fallback_reason: str | None = None


class ResolutionPhotoSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    preview_url: str
    mime_type: str
    size_bytes: int
    caption: str | None = None
    uploaded_at: datetime | None = None


class CaseStage(BaseModel):
    """One step of a case. ``at`` is when it finished, or started if current."""

    model_config = ConfigDict(extra="forbid")

    key: str
    state: str = Field(pattern="^(done|current|pending)$")
    at: datetime | None = None
    due_at: datetime | None = None
    detail: str | None = None


class EscalationEventSummary(BaseModel):
    event_id: UUID
    kind: str
    reason: str
    from_level: str | None = None
    to_level: Literal["DUTY", "SUPERVISOR", "SENIOR"]
    level_started_at: datetime
    level_due_at: datetime
    service_due_at: datetime
    policy_version: PolicyVersion
    occurred_at: datetime


class EscalationNotificationSummary(BaseModel):
    kind: str
    level: Literal["DUTY", "SUPERVISOR", "SENIOR"]
    level_due_at: datetime
    delivered_at: datetime


class EscalationSummary(BaseModel):
    level: Literal["DUTY", "SUPERVISOR", "SENIOR"]
    level_started_at: datetime
    level_due_at: datetime
    service_due_at: datetime
    policy_version: PolicyVersion
    intervention_required: bool
    history: list[EscalationEventSummary] = Field(default_factory=list)
    notifications: list[EscalationNotificationSummary] = Field(default_factory=list)


class GrievanceStatusResponse(_PolicyResponse):
    """Public, read-only lookup by #GRV. No identity is exposed."""

    model_config = ConfigDict(extra="forbid")

    grievance_id: str
    status: GrievanceStatus
    category_id: CategoryId | None = None
    category_label: str | None = None
    responsible_department_id: DepartmentId | None = None
    broad_location_taluka: str | None = None
    priority: Urgency | None = None
    scrubbed_summary: str | None = None
    submitted_at: datetime | None = None
    resolution_text: str | None = None
    dispute_count: int = 0
    proof_photo_required: bool = False
    routing_lane: str | None = None
    solver_path: str | None = None
    incident_code: str | None = None
    citizen_photos: list[ResolutionPhotoSummary] = Field(default_factory=list)
    resolution_photos: list[ResolutionPhotoSummary] = Field(default_factory=list)
    official_notices: list[VerifiedNotice] = Field(default_factory=list)
    current_stage: str | None = None
    stages: list[CaseStage] = Field(default_factory=list)
    expected_by: datetime | None = None
    last_update_at: datetime | None = None
    escalation: EscalationSummary | None = None
    handled_by: str | None = None
    handling_reason_code: str | None = None
    department_reason_code: str | None = None
    field_definitions: list[PolicyFieldDefinition] = Field(default_factory=list)
    policy_answers: dict[PolicyFieldId, PolicyAnswer] = Field(default_factory=dict)
    field_errors: list[PolicyFieldError] = Field(default_factory=list)


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: FeedbackDecision
    receipt_token: str | None = Field(
        default=None, description="Required for Confirm/Dispute. Query-string login bypass is removed."
    )
    note: str | None = None


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grievance_id: str
    status: GrievanceStatus
    accepted: bool = True


__all__ = [
    "DraftCard",
    "StartSessionRequest",
    "ReplyRequest",
    "EditRequest",
    "DraftSessionResponse",
    "ConfirmCommitResponse",
    "ResolutionPhotoSummary",
    "GrievanceStatusResponse",
    "FeedbackRequest",
    "FeedbackResponse",
]
