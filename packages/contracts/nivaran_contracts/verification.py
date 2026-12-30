"""Versioned content exchanged by intake, planning and verification."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Note = Annotated[str, Field(min_length=1, max_length=1000)]
Identifier = Annotated[str, Field(min_length=1, max_length=48)]
Confidence = Annotated[float, Field(ge=0, le=1)]
ADVISORY = "AI-Assisted Verification — Not Verified Fact"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class IntakeImageSummary(Contract):
    issue_visible: bool | None
    scene_summary: Annotated[str, Field(max_length=500)]
    landmark_cues: list[Identifier] = Field(max_length=8)
    quality_ok: bool | None
    image_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class ChecklistItem(Contract):
    id: Identifier
    requirement: Note
    evidence_kind: Literal["VISUAL", "DOCUMENTED"]


class VerificationBrief(Contract):
    expected_solution: Note
    requires_visual_proof: bool
    department_checklists: dict[Identifier, Annotated[list[ChecklistItem], Field(min_length=1, max_length=10)]] = Field(min_length=1, max_length=20)


class JudgeVerdict(Contract):
    requires_human_review: bool = False
    evidence_findings: list[str] = Field(default_factory=list,max_length=6)
    location_match: Literal["SUPPORTED","UNCERTAIN","MISMATCH"] | None = None
    public_explanation: list[Note] = Field(default_factory=list,max_length=3)
    verdict: Literal["PASS", "REVISION_REQUESTED"]
    confidence: Confidence
    matched_items: list[Identifier] = Field(max_length=10)
    mismatch_reason: Note | None
    advisory_label: Literal["AI-Assisted Verification — Not Verified Fact"] = ADVISORY

    @model_validator(mode="after")
    def require_revision_reason(self):
        if self.verdict == "REVISION_REQUESTED" and not self.mismatch_reason:
            raise ValueError("Revision requires a reason")
        return self
