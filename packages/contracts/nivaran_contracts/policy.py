"""Policy-aware wire contracts, independent of storage and activation.

Without validation context, IDs are limited to the supplied V1--V4 vocabulary.
An authoritative reader may pass ``context={"policy_codes": PolicyCodeSet(...)}``
to validate against one exact snapshot. Context is server-owned, never payload data.
Accepting an ID here does not activate its policy or authorize an action.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    StringConstraints,
    ValidationInfo,
    model_validator,
)


@dataclass(frozen=True)
class PolicyCodeSet:
    """Membership supplied by a trusted policy reader, not a permission grant."""

    category_ids: frozenset[str]
    department_ids: frozenset[str]

    def __post_init__(self) -> None:
        # Freeze even if a reader supplied mutable sets.
        for attr, prefix in (("category_ids", "C"), ("department_ids", "D")):
            codes = frozenset(getattr(self, attr))
            if not codes or any(
                not isinstance(code, str)
                or not re.fullmatch(prefix + r"[0-9]{3}", code)
                or code == prefix + "000"
                for code in codes
            ):
                raise ValueError(f"{attr} must contain canonical nonzero IDs")
            object.__setattr__(self, attr, codes)

    @classmethod
    def for_version(cls, version: str) -> PolicyCodeSet:
        """Known package vocabulary; a future loader supplies actual snapshot IDs."""
        counts = {"V1": (30, 20), "V2": (40, 28), "V3": (50, 28), "V4": (60, 28)}
        if version not in counts:
            raise ValueError("unsupported policy version")
        categories, departments = counts[version]
        return cls(
            frozenset(f"C{i:03d}" for i in range(1, categories + 1)),
            frozenset(f"D{i:03d}" for i in range(1, departments + 1)),
        )


SUPPORTED_POLICY_CODES = PolicyCodeSet.for_version("V4")


def _member(value: str, info: ValidationInfo, kind: str) -> str:
    codes = SUPPORTED_POLICY_CODES
    if info.context is not None:
        if not isinstance(info.context, dict):
            raise ValueError("policy validation context must be a dictionary")
        if "policy_codes" in info.context:
            codes = info.context["policy_codes"]
            if not isinstance(codes, PolicyCodeSet):
                raise ValueError("policy_codes must be a trusted PolicyCodeSet")
    if value not in getattr(codes, kind + "_ids"):
        raise ValueError(f"unknown {kind} ID in policy snapshot")
    return value


def _category(value: str, info: ValidationInfo) -> str:
    return _member(value, info, "category")


def _department(value: str, info: ValidationInfo) -> str:
    return _member(value, info, "department")


CategoryId = Annotated[str, StringConstraints(pattern=r"^C[0-9]{3}$"), AfterValidator(_category)]
DepartmentId = Annotated[str, StringConstraints(pattern=r"^D[0-9]{3}$"), AfterValidator(_department)]
PolicyVersion = Annotated[str, StringConstraints(pattern=r"^V[1-9][0-9]*$")]
PolicyFieldId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
PolicyAnswer = StrictStr | StrictBool | StrictInt | Annotated[StrictFloat, Field(allow_inf_nan=False)]
PositiveHours = Annotated[int, Field(strict=True, gt=0)]


class PolicyFieldDefinition(BaseModel):
    """Normalized fields.csv row. Answer evaluation belongs to the policy engine."""

    model_config = ConfigDict(extra="forbid")
    field_id: PolicyFieldId
    prompt: str = Field(min_length=1)
    type: Literal["text", "integer", "boolean", "enum"]
    constraint: str = ""

    @model_validator(mode="after")
    def valid_definition(self):
        if not self.prompt.strip():
            raise ValueError("field prompt must not be blank")
        if self.type == "integer":
            match = re.fullmatch(r"(-?[0-9]+)\.\.(-?[0-9]+)", self.constraint)
            if not match or int(match[1]) > int(match[2]):
                raise ValueError("integer constraint must be an inclusive a..b range")
        elif self.type == "enum":
            choices = self.constraint.split("|")
            if (
                any(not choice.strip() or choice != choice.strip() for choice in choices)
                or len(set(choices)) != len(choices)
            ):
                raise ValueError("enum choices must be unique nonempty exact values")
        elif self.constraint:
            raise ValueError("text and boolean fields have no constraint")
        return self


class PolicyFieldError(BaseModel):
    """Safe error metadata; never include a citizen's rejected answer."""

    model_config = ConfigDict(extra="forbid")
    field_id: PolicyFieldId
    code: Literal["missing", "invalid"]


class PolicyDecision(BaseModel):
    """Effective-policy result shape, not an evaluator or execution permission."""

    model_config = ConfigDict(extra="forbid")
    policy_version: PolicyVersion
    category_id: CategoryId
    department_id: DepartmentId
    taluka: str = Field(min_length=1)
    sla_days: int = Field(strict=True, gt=0)
    sensitive: StrictBool
    identity_hiding: StrictBool
    auto_resolution_allowed: StrictBool
    requires_review: StrictBool
    mask_identity: StrictBool
    required_fields: list[PolicyFieldId] = Field(default_factory=list)
    evidence_mode: Literal["original", "before_after", "officer_note"] = "original"
    escalation_hours: tuple[PositiveHours, PositiveHours] = (24, 12)
    matched_local_rule: bool = False

    @model_validator(mode="after")
    def preserve_protection(self):
        protected = self.sensitive or self.identity_hiding or not self.auto_resolution_allowed
        if protected and not self.requires_review:
            raise ValueError("protected policy decisions require human review")
        if (self.sensitive or self.identity_hiding) and not self.mask_identity:
            raise ValueError("sensitive or identity-hidden decisions require masking")
        if len(set(self.required_fields)) != len(self.required_fields):
            raise ValueError("required_fields must be unique")
        return self


class PolicyEvaluation(PolicyDecision):
    """Side-effect-free assessment; eligibility never authorizes closure.

    Citizen answers/text are deliberately absent from this result. Only field IDs,
    error codes and policy-owned definitions are returned for follow-up.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    snapshot_checksum: str = Field(pattern=r"^[0-9a-f]{64}$")
    department_name: str
    default_assignee: str
    mock_webhook_id: str
    submitted_on: date
    submitted_at: datetime | None = None
    due_date: date
    sla_due_at: datetime | None = None
    overdue: bool | None = None
    privacy_mode: Literal["ANONYMOUS", "IDENTIFIED", "MASKED_RELAY"]
    routing_lane: Literal["AI_LANE", "HUMAN_QUEUE"]
    reason_code: str
    review_reasons: tuple[str, ...]
    field_definitions: tuple[PolicyFieldDefinition, ...]
    field_errors: tuple[PolicyFieldError, ...]
    missing_fields: tuple[PolicyFieldId, ...]
    invalid_fields: tuple[PolicyFieldId, ...]
    answer_error: Literal["invalid_answers_json", "answers_must_be_object"] | None = None
    answers_complete: StrictBool
    evidence_requirements: tuple[Literal["original_safeguards", "before_photo", "after_photo", "officer_work_note"], ...]
    closure_authorized: Literal[False] = False
