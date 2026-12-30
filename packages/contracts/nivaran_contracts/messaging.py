"""SQS handoff contract: ``grievance.submitted`` (Part 1 -> Part 2).

Published immediately after the #GRV row and AI_SYSTEM audit log commit. The
payload is a lightweight, PII-free pointer; Part 2 workers fetch full detail by
``grievance_id``. ``sensitive`` / ``identity_hiding`` are hard-guard inputs for
the Part 2 policy gate.
"""

from __future__ import annotations

import secrets
from typing import Literal
from uuid import UUID
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, model_serializer

from .enums import Urgency
from .policy import CategoryId, DepartmentId, PolicyVersion

EVENT_TYPE_GRIEVANCE_SUBMITTED = "grievance.submitted"
MESSAGING_SCHEMA_VERSION = "1.0"


def new_event_id() -> str:
    return "evt_" + secrets.token_hex(12)


class GrievanceSubmittedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grievance_id: str
    draft_id: str
    category_id: CategoryId
    department_id: DepartmentId
    broad_location_taluka: str | None = None
    priority: Urgency = Urgency.MEDIUM
    sensitive: bool = False
    identity_hiding: bool = False
    policy_version: PolicyVersion | None = None
    langfuse_trace_url: str | None = None

    @model_serializer(mode="wrap")
    def serialize_policy_metadata(self, handler):
        data = handler(self)
        if self.policy_version is None:
            data.pop("policy_version", None)
        return data


class GrievanceSubmittedEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(default_factory=new_event_id)
    event_type: str = Field(default=EVENT_TYPE_GRIEVANCE_SUBMITTED)
    schema_version: str = Field(default=MESSAGING_SCHEMA_VERSION)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: GrievanceSubmittedPayload


__all__ = [
    "EVENT_TYPE_GRIEVANCE_SUBMITTED",
    "MESSAGING_SCHEMA_VERSION",
    "new_event_id",
    "GrievanceSubmittedPayload",
    "GrievanceSubmittedEvent",
]


class IncidentWorkflowEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    incident_id: UUID
    work_round: int = Field(ge=1)
    workflow_version: int = Field(ge=1)
    policy_version: PolicyVersion | None = None

    @model_serializer(mode="wrap")
    def serialize_policy_metadata(self, handler):
        data = handler(self)
        if self.policy_version is None:
            data.pop("policy_version", None)
        return data


class WorkOrderSubmitted(IncidentWorkflowEvent):
    work_order_id: UUID
    submission_version: int = Field(ge=1)


class SlaWorkflowEvent(IncidentWorkflowEvent):
    work_order_id: UUID
    deadline_version: int = Field(ge=1)
    tier: Literal["WATCH", "HIGH_RISK", "CRITICAL", "BREACHED"]
    audience_key: str
