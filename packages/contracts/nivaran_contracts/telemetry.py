"""Versioned, public-only evaluator event contract."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Stage = Literal["INTAKE", "ENRICHMENT", "POLICY", "PLANNER", "OPERATIONS", "JUDGE", "CITIZEN"]
Actor = Literal["AI_SYSTEM", "SYSTEM", "HUMAN_OFFICER", "CITIZEN"]


class TelemetryEvent(BaseModel):
    version: Literal[1] = 1
    event_id: str
    case_id: str
    occurred_at: datetime
    stage: Stage
    kind: str
    actor: Actor
    summary: str
    transition: str | None = None
    model: str | None = None
    confidence: float | None = None
    policy_rule: str | None = None
    verdict: str | None = None
    precedent_ids: list[str] = []
    retrieval: str | None = None
    channel: str | None = None
    dispatch_status: str | None = None
