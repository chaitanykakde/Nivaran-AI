"""Nivaran AI Part 1 shared contracts.

Single source of truth for enums, the normalized InboundEvent, API request/response
schemas, the AI_SYSTEM audit payload, SQS handoff contract, and SHA-256 token utils.
"""

from __future__ import annotations

from .audit import AI_SYSTEM_ACTOR, AiSystemAuditPayload
from .policy import (
    CategoryId, DepartmentId, PolicyAnswer, PolicyCodeSet, PolicyDecision, PolicyEvaluation,
    PolicyFieldDefinition, PolicyFieldError, PolicyFieldId, PolicyVersion,
    SUPPORTED_POLICY_CODES,
)
from .enums import (
    CATEGORY_CODES,
    DEPARTMENT_CODES,
    FALLBACK_DEPARTMENT_CODE,
    CategoryCode,
    Channel,
    DepartmentCode,
    DraftStatus,
    FeedbackDecision,
    GeoSource,
    GrievanceStatus,
    PrivacyMode,
    TranscriptSource,
    Urgency,
)
from .events import AuthContext, GeoCoords, InboundEvent, MediaRef, SCHEMA_VERSION
from .messaging import (
    EVENT_TYPE_GRIEVANCE_SUBMITTED,
    MESSAGING_SCHEMA_VERSION,
    GrievanceSubmittedEvent,
    GrievanceSubmittedPayload,
    new_event_id,
)
from .schemas import (
    ConfirmCommitResponse,
    DraftCard,
    DraftSessionResponse,
    EditRequest,
    FeedbackRequest,
    FeedbackResponse,
    GrievanceStatusResponse,
    ReplyRequest,
    ResolutionPhotoSummary,
    StartSessionRequest,
)
from .tokens import (
    TOKEN_HASH_ALG,
    TOKEN_HASH_LEN,
    generate_blind_relay_alias,
    generate_token,
    hash_token,
    verify_token,
)

__version__ = "0.1.0"

__all__ = [
    "CategoryId", "DepartmentId", "PolicyAnswer", "PolicyCodeSet", "PolicyDecision", "PolicyEvaluation",
    "PolicyFieldDefinition", "PolicyFieldError", "PolicyFieldId", "PolicyVersion",
    "SUPPORTED_POLICY_CODES",
    # enums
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
    # events
    "SCHEMA_VERSION",
    "InboundEvent",
    "MediaRef",
    "GeoCoords",
    "AuthContext",
    # schemas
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
    # audit
    "AI_SYSTEM_ACTOR",
    "AiSystemAuditPayload",
    # messaging
    "EVENT_TYPE_GRIEVANCE_SUBMITTED",
    "MESSAGING_SCHEMA_VERSION",
    "GrievanceSubmittedEvent",
    "GrievanceSubmittedPayload",
    "new_event_id",
    # tokens
    "TOKEN_HASH_ALG",
    "TOKEN_HASH_LEN",
    "generate_token",
    "hash_token",
    "verify_token",
    "generate_blind_relay_alias",
]

from .verification import IntakeImageSummary, VerificationBrief, JudgeVerdict
from .agent_tools import PlannerResult, ToolResult
