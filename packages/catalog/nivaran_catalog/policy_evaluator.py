"""One deterministic policy assessment over one pinned, validated snapshot.

No clock reads, database calls, model calls, logging, case edits or closure actions.
Runtime callers retain the original report/answers and apply decisions in Phase 4.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from types import MappingProxyType
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nivaran_contracts import GrievanceStatus, PolicyEvaluation, PolicyFieldDefinition, PolicyFieldError, PrivacyMode
from .locks import FALLBACK_DEPARTMENT_ID, is_policy_locked
from .policy_snapshots import DIRECTORY, FIELDS, LOCAL, MASTER, InvalidStoredSnapshot, ValidatedSnapshot, restore_snapshot
from .talukas import TALUKA_NAMES

DISTRICT_ZONE = "Asia/Kolkata"


class PolicyInputError(ValueError):
    """Safe input failure. Callers must retain the report and require correction/review."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _district_zone():
    # Resolve lazily so importing legacy catalog helpers does not require timezone
    # data. The catalog package declares tzdata for portable timestamp evaluation.
    try:
        return ZoneInfo(DISTRICT_ZONE)
    except ZoneInfoNotFoundError:
        raise PolicyInputError("timezone_unavailable") from None


class EvaluationContext(BaseModel):
    """Trusted case state, never instructions extracted from complaint text."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    status: GrievanceStatus | None = None
    context_health: str | None = Field(default=None, max_length=48)
    is_compound: StrictBool = False
    misconduct: StrictBool = False
    unmapped_location: StrictBool = False
    llm_unavailable: StrictBool = False
    prior_sensitive: StrictBool = False
    prior_identity_hiding: StrictBool = False
    prior_review_required: StrictBool = False
    privacy_requested: StrictBool = False
    privacy_mode: PrivacyMode = PrivacyMode.ANONYMOUS
    secondary_category_ids: tuple[str, ...] = ()


def parse_answers(answers: str | dict | None) -> dict:
    """JSON object only; reject duplicate keys/nonstandard constants without echoing values."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError
            result[key] = value
        return result

    def constant(_value):
        raise ValueError

    if answers is None:
        return {}
    if isinstance(answers, str):
        try:
            answers = json.loads(answers, object_pairs_hook=pairs, parse_constant=constant)
        except (ValueError, RecursionError):
            raise PolicyInputError("invalid_answers_json") from None
    if not isinstance(answers, dict) or any(not isinstance(key, str) for key in answers):
        raise PolicyInputError("answers_must_be_object")
    return answers


def valid_answer(definition: dict, value) -> bool:
    kind = definition["type"]
    if kind == "text":
        return isinstance(value, str) and bool(value.strip())
    if kind == "boolean":
        return type(value) is bool
    if kind == "enum":
        return isinstance(value, str) and value in definition["constraint"].split("|")
    if kind == "integer":
        low, high = (int(part) for part in definition["constraint"].split(".."))
        if type(value) is int:
            return low <= value <= high
        return type(value) is float and math.isfinite(value) and value.is_integer() and low <= value <= high
    return False


def _local_date(value):
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise PolicyInputError("timezone_required")
        zone = _district_zone()
        try:
            return value.astimezone(zone).date()
        except (ValueError, OverflowError):
            raise PolicyInputError("date_out_of_range") from None
    if type(value) is date:
        return value
    raise PolicyInputError("date_required")


class PolicyEvaluator:
    """Compile once, assess repeatedly. No active-version cache or global mutation."""

    def __init__(self, snapshot: ValidatedSnapshot):
        if not isinstance(snapshot, ValidatedSnapshot):
            raise InvalidStoredSnapshot("A complete validated policy snapshot is required.")
        try:
            self._snapshot = restore_snapshot(snapshot.document, snapshot.checksum)
        except (ValueError, RecursionError):
            raise InvalidStoredSnapshot("Policy snapshot integrity or validation failed.") from None
        files = self._snapshot.document["files"]
        self._departments = MappingProxyType({row["department_id"]: row for row in files[DIRECTORY]})
        self._categories = MappingProxyType({row["category_id"]: row for row in files[MASTER]})
        self._local = MappingProxyType({(row["category_id"], row["taluka"]): row for row in files[LOCAL]})
        self._fields = MappingProxyType({row["field_id"]: row for row in files[FIELDS]})

    @classmethod
    def from_record(cls, record: dict) -> PolicyEvaluator:
        """Accept a complete current_policy/get_snapshot registry record, without DB I/O."""
        if not isinstance(record, dict):
            raise InvalidStoredSnapshot("A complete policy registry record is required.")
        snapshot = restore_snapshot(record.get("document"), record.get("checksum"))
        if record.get("version") != snapshot.version:
            raise PolicyInputError("snapshot_version_mismatch")
        return cls(snapshot)

    @property
    def version(self):
        return self._snapshot.version

    @property
    def checksum(self):
        return self._snapshot.checksum

    @property
    def document(self):
        return self._snapshot.document

    def evaluate(self, *, category_id: str, taluka: str, submitted_on: date | datetime,
                 answers: str | dict | None = None, as_of: date | datetime | None = None,
                 context: EvaluationContext | None = None) -> PolicyEvaluation:
        if not isinstance(category_id, str) or category_id not in self._categories:
            raise PolicyInputError("unknown_category")
        if context is not None and not isinstance(context, EvaluationContext):
            raise PolicyInputError("invalid_context")
        context = context or EvaluationContext()
        if not isinstance(taluka, str) or (taluka not in TALUKA_NAMES and not
                (taluka == "UNMAPPED" and context.unmapped_location)):
            raise PolicyInputError("unknown_taluka")
        primary = self._categories[category_id]
        secondary = []
        for secondary_id in context.secondary_category_ids:
            if secondary_id not in self._categories:
                raise PolicyInputError("unknown_secondary_category")
            secondary.append(self._categories[secondary_id])
        local = self._local.get((category_id, taluka))
        department_id = local["department_id"] if local else primary["responsible_department_id"]
        sla_days = local["sla_days"] if local else primary["sla_days"]
        if context.is_compound or context.misconduct:
            department_id = FALLBACK_DEPARTMENT_ID
        department = self._departments[department_id]
        # Local overrides use the selected department's demo duty officer. This
        # label is not an authenticated officer-account assignment.
        assignee = (department["department_name"] + " - Duty Officer (Demo)"
                    if local or context.is_compound or context.misconduct else primary["default_assignee"])
        sensitive = context.prior_sensitive or any(row["sensitive"] for row in [primary, *secondary])
        hidden = context.prior_identity_hiding or context.misconduct or any(row["identity_hiding"] for row in [primary, *secondary])
        auto_allowed = all(row["auto_resolution_allowed"] for row in [primary, *secondary])
        _, reasons = is_policy_locked(category_id=category_id, sensitive=sensitive, identity_hiding=hidden,
                                      auto_resolution_allowed=auto_allowed, department_id=department_id,
                                      status=context.status, context_health=context.context_health)
        reasons = list(reasons)
        for row in [primary, *secondary]:
            rule = self._local.get((row["category_id"], taluka))
            if rule and rule["require_review"]:
                reasons.append("LOCAL_REVIEW_REQUIRED")
        if context.prior_review_required:
            reasons.append("PRIOR_HUMAN_REVIEW")
        if context.context_health not in {None, "OK", "NOVEL_CASE", "DEGRADED_POLICY", "DEGRADED_VECTOR"}:
            reasons.append("DEGRADED_CONTEXT")
        for enabled, reason in ((context.is_compound, "MULTI_DEPT_COORDINATION"),
                                (context.misconduct, "MISCONDUCT_ALLEGATION"),
                                (context.unmapped_location, "UNMAPPED_LOCATION_TRIAGE"),
                                (context.llm_unavailable, "LLM_UNAVAILABLE")):
            if enabled:
                reasons.append(reason)
        reasons = tuple(dict.fromkeys(reasons))
        requires_review = bool(reasons)
        mask = sensitive or hidden or context.privacy_requested or context.privacy_mode == PrivacyMode.MASKED_RELAY
        reason_code = next((reason for flag, reason in (
            (context.misconduct, "MISCONDUCT_ALLEGATION"), (context.unmapped_location, "UNMAPPED_LOCATION_TRIAGE"),
            (context.llm_unavailable, "LLM_UNAVAILABLE"), (context.is_compound, "MULTI_DEPT_COORDINATION"),
        ) if flag), reasons[0] if reasons else "ELIGIBLE_AUTO")

        answer_error = None
        try:
            answer_object = parse_answers(answers)
        except PolicyInputError as exc:
            # Keep urgent routing/privacy decisions available even when the
            # answer payload needs repair. Never echo the malformed contents.
            answer_object = {}
            answer_error = exc.code
        definitions = tuple(PolicyFieldDefinition.model_validate(self._fields[field]) for field in primary["required_fields"])
        errors = []
        for definition in definitions:
            field = definition.field_id
            if field not in answer_object:
                errors.append(PolicyFieldError(field_id=field, code="missing"))
            elif not valid_answer(self._fields[field], answer_object[field]):
                errors.append(PolicyFieldError(field_id=field, code="invalid"))

        original_date = _local_date(submitted_on)
        due_at = None
        submitted_at = None
        try:
            due_date = original_date + timedelta(days=sla_days)
            if isinstance(submitted_on, datetime):
                submitted_at = submitted_on.astimezone(timezone.utc)
                due_at = (submitted_on.astimezone(_district_zone()) + timedelta(days=sla_days)).astimezone(timezone.utc)
        except (OverflowError, ValueError):
            raise PolicyInputError("deadline_out_of_range") from None
        overdue = None
        if as_of is not None:
            check_date = _local_date(as_of)
            overdue = due_at < as_of if due_at is not None and isinstance(as_of, datetime) else due_date < check_date
        mode = primary["evidence_mode"]
        proof = {"original": ("original_safeguards",),
                 "before_after": ("original_safeguards", "before_photo", "after_photo"),
                 "officer_note": ("original_safeguards", "officer_work_note")}[mode]
        return PolicyEvaluation(
            policy_version=self.version, snapshot_checksum=self.checksum, category_id=category_id,
            department_id=department_id, department_name=department["department_name"], default_assignee=assignee,
            mock_webhook_id=department["mock_webhook_id"], taluka=taluka, sla_days=sla_days,
            sensitive=sensitive, identity_hiding=hidden, auto_resolution_allowed=auto_allowed,
            requires_review=requires_review, mask_identity=mask, privacy_mode="MASKED_RELAY" if mask else context.privacy_mode.value,
            required_fields=list(primary["required_fields"]), evidence_mode=mode,
            escalation_hours=tuple(primary["escalation_hours"]), matched_local_rule=local is not None,
            submitted_on=original_date, submitted_at=submitted_at, due_date=due_date, sla_due_at=due_at, overdue=overdue,
            routing_lane="HUMAN_QUEUE" if requires_review else "AI_LANE", reason_code=reason_code, review_reasons=reasons,
            field_definitions=definitions, field_errors=tuple(errors),
            missing_fields=tuple(error.field_id for error in errors if error.code == "missing"),
            invalid_fields=tuple(error.field_id for error in errors if error.code == "invalid"),
            answer_error=answer_error, answers_complete=not errors and answer_error is None,
            evidence_requirements=proof,
        )
