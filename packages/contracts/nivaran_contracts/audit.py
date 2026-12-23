"""AI_SYSTEM audit payload contract.

Every system/agent action that touches a draft or grievance emits one of these.
Only PII-scrubbed text is ever recorded (``scrubbed_input``); raw citizen text,
tokens, and identity references must never appear here.
"""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

AI_SYSTEM_ACTOR = "AI_SYSTEM"


class AiSystemAuditPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str = Field(default=AI_SYSTEM_ACTOR)
    action: str = Field(..., description="e.g. draft.started, draft.clarified, grievance.committed")
    draft_id: str | None = None
    grievance_id: str | None = None
    scrubbed_input: str | None = Field(
        default=None, description="PII-scrubbed text only; never raw citizen input."
    )
    model_meta: dict = Field(default_factory=dict, description="Non-PII model/trace metadata.")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


__all__ = ["AI_SYSTEM_ACTOR", "AiSystemAuditPayload"]
