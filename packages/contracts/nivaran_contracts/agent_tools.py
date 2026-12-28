"""Planner response and deterministic action contracts."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from .verification import Confidence, Contract, Identifier, Note, VerificationBrief
from .notices import NoticeResolution


class Informational(Contract):
    tool: Literal["auto_resolve_informational"]
    resolution_text: Note
    catalog_reference_ids: list[Identifier] = Field(max_length=8)


class DepartmentTask(Contract):
    department_id: Identifier
    instructions: Note
    precedent_ids: list[Identifier] = Field(default_factory=list, max_length=8)
    depends_on_department_ids: list[Identifier] = Field(default_factory=list, max_length=19)


class Dispatch(DepartmentTask):
    tool: Literal["open_department_work_order"]


class Joint(Contract):
    tool: Literal["open_joint_work_order"]
    tasks: list[DepartmentTask] = Field(min_length=2, max_length=20)


class Chronic(Contract):
    tool: Literal["flag_chronic_recurrence"]
    recommendation: Note


class Handoff(Contract):
    tool: Literal["handoff_to_human"]
    reason_code: Identifier
    draft_brief: Note


Tool = Annotated[Informational | NoticeResolution | Dispatch | Joint | Chronic | Handoff, Field(discriminator="tool")]


class PlannerResult(Contract):
    public_explanation: list[Note] = Field(default_factory=list,max_length=3)
    plan_summary: Note
    confidence: Confidence
    reason_code: Identifier
    tool_calls: list[Tool] = Field(min_length=1, max_length=2)
    verification_brief: VerificationBrief | None

    @model_validator(mode="after")
    def check_disposition(self):
        main = [tool for tool in self.tool_calls if not isinstance(tool, Chronic)]
        if len(main) != 1 or isinstance(main[0], (Dispatch, Joint)) != (self.verification_brief is not None):
            raise ValueError("Supply one disposition and a brief exactly when dispatching")
        return self


class ToolResult(Contract):
    incident_id: UUID
    state: Identifier
    order_ids: list[UUID] = Field(default_factory=list)
