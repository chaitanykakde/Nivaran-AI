"""LLM I/O contracts for the intake agent (strict JSON, ID-locked).

The agent reuses nivaran_contracts for all domain enums/codes; these models only
describe the structured output we require from the LLM, validated before use.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from nivaran_contracts import Urgency


class LLMExtraction(BaseModel):
    """Structured slots the LLM must return, grounded in the live catalog.

    category_id / broad_location_taluka MUST be chosen from the compact catalog
    projection handed to the model; invalid values are caught and routed to the
    D020 fallback / human review by the deterministic policy gate.
    """

    model_config = ConfigDict(extra="ignore")

    category_id: str = Field(..., description="A C0xx code from the provided catalog.")
    broad_location_taluka: str | None = Field(default=None)
    broad_location_locality: str | None = Field(default=None)
    urgency: Urgency = Urgency.MEDIUM
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reasoning: str = Field(default="", description="Short, PII-free rationale.")


__all__ = ["LLMExtraction"]
