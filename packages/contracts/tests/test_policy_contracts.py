"""Version membership and wire compatibility for the extension contracts."""
import json

import pytest
from pydantic import TypeAdapter, ValidationError

import nivaran_contracts as nc


@pytest.mark.parametrize("version,category_count,department_count", [
    ("V1", 30, 20), ("V2", 40, 28), ("V3", 50, 28), ("V4", 60, 28),
])
def test_every_supplied_id_round_trips_across_api_and_event_contracts(version, category_count, department_count):
    context = {"policy_codes": nc.PolicyCodeSet.for_version(version)}
    for number in range(1, category_count + 1):
        category = f"C{number:03d}"
        department = f"D{(number - 1) % department_count + 1:03d}"
        card = nc.DraftCard.model_validate({"category_id": category, "responsible_department_id": department}, context=context)
        draft = nc.DraftSessionResponse(draft_id="d1", status="NEEDS_INFO", draft_card=card, policy_version=version)
        assert nc.DraftSessionResponse.model_validate_json(draft.model_dump_json(), context=context) == draft
        edit = nc.EditRequest.model_validate_json(json.dumps({"category_id": category}), context=context)
        assert edit.category_id == category
        status = nc.GrievanceStatusResponse.model_validate({
            "grievance_id": "GRV-2026-000001", "status": "SUBMITTED",
            "category_id": category, "responsible_department_id": department,
        }, context=context)
        assert json.loads(status.model_dump_json())["category_id"] == category
        event = nc.GrievanceSubmittedEvent.model_validate({"payload": {
            "grievance_id": "GRV-2026-000001", "draft_id": "d1",
            "category_id": category, "department_id": department, "policy_version": version,
        }}, context=context)
        assert nc.GrievanceSubmittedEvent.model_validate_json(event.model_dump_json(), context=context) == event


@pytest.mark.parametrize("model,field,bad", [
    (nc.DraftCard, "category_id", "C000"), (nc.DraftCard, "category_id", "C061"),
    (nc.DraftCard, "category_id", "C999"), (nc.DraftCard, "category_id", "c031"),
    (nc.DraftCard, "category_id", "C31"), (nc.DraftCard, "category_id", " C031"),
    (nc.DraftCard, "category_id", "C٠٣١"), (nc.DraftCard, "category_id", 31),
    (nc.DraftCard, "responsible_department_id", "D000"),
    (nc.DraftCard, "responsible_department_id", "D029"),
    (nc.DraftCard, "responsible_department_id", "D999"),
    (nc.EditRequest, "category_id", "C999"),
    (nc.DraftCard, "secondary_category_ids", ["C001", "C999"]),
])
def test_unknown_or_malformed_ids_reject(model, field, bad):
    with pytest.raises(ValidationError):
        model.model_validate({field: bad})


@pytest.mark.parametrize("version,category,department", [
    ("V1", "C031", "D021"), ("V2", "C041", None), ("V3", "C051", None),
])
def test_context_rejects_ids_not_in_that_version(version, category, department):
    context = {"policy_codes": nc.PolicyCodeSet.for_version(version)}
    with pytest.raises(ValidationError):
        nc.DraftCard.model_validate({"category_id": category}, context=context)
    if department:
        with pytest.raises(ValidationError):
            nc.DraftCard.model_validate({"responsible_department_id": department}, context=context)


def test_membership_is_snapshot_based_not_just_a_larger_fixed_enum():
    context = {"policy_codes": nc.PolicyCodeSet(frozenset({"C001", "C101"}), frozenset({"D020", "D101"}))}
    assert nc.DraftCard.model_validate({"category_id": "C101", "responsible_department_id": "D101"}, context=context).category_id == "C101"
    with pytest.raises(ValidationError):
        nc.DraftCard.model_validate({"category_id": "C002"}, context=context)
    # Payload content cannot replace the trusted context or declare a new version active.
    with pytest.raises(ValidationError):
        nc.EditRequest.model_validate({"category_id": "C101", "policy_codes": {"category_ids": ["C101"]}})
    with pytest.raises(ValidationError):
        nc.DraftCard.model_validate({"category_id": "C001"}, context={"policy_codes": None})


def test_membership_sets_are_immutable_and_validated():
    categories = {"C001"}
    codes = nc.PolicyCodeSet(categories, {"D020"})
    categories.add("C002")
    assert codes.category_ids == frozenset({"C001"})
    for bad in ({"C000"}, {"C1"}, set()):
        with pytest.raises(ValueError):
            nc.PolicyCodeSet(bad, {"D020"})
    with pytest.raises(ValueError):
        nc.PolicyCodeSet.for_version("V99")


def test_legacy_models_and_enum_exports_remain_compatible():
    assert nc.CategoryCode.C030.value == "C030"
    assert nc.DepartmentCode.D020.value == "D020"
    assert len(nc.CATEGORY_CODES) == 30 and len(nc.DEPARTMENT_CODES) == 20
    assert str(nc.FALLBACK_DEPARTMENT_CODE) == "D020"
    card = nc.DraftCard(category_id=nc.CategoryCode.C001, responsible_department_id=nc.DepartmentCode.D001)
    assert card.category_id == "C001" and isinstance(card.category_id, str)
    old = nc.DraftSessionResponse.model_validate_json('{"draft_id":"d1","status":"NEEDS_INFO","draft_card":{}}')
    assert old.policy_version is None and old.field_definitions == [] and old.policy_answers == {}
    assert old.field_errors == []
    legacy_json = json.loads(old.model_dump_json())
    assert not {"policy_version", "field_definitions", "policy_answers", "field_errors"} & legacy_json.keys()
    payload = nc.GrievanceSubmittedPayload(grievance_id="GRV-2026-000001", draft_id="d1", category_id="C001", department_id="D001")
    assert "policy_version" not in json.loads(payload.model_dump_json())


def test_incident_event_version_metadata_is_optional_and_round_trips():
    from nivaran_contracts.messaging import WorkOrderSubmitted

    old = {"incident_id": "00000000-0000-4000-8000-000000000001", "work_order_id": "00000000-0000-4000-8000-000000000002",
           "work_round": 1, "workflow_version": 1, "submission_version": 1}
    event = WorkOrderSubmitted.model_validate(old)
    assert "policy_version" not in json.loads(event.model_dump_json())
    updated = WorkOrderSubmitted.model_validate({**old, "policy_version": "V4"})
    assert WorkOrderSubmitted.model_validate_json(updated.model_dump_json()).policy_version == "V4"


def test_policy_answers_keep_json_types_including_false_and_zero():
    draft = nc.DraftSessionResponse(draft_id="d1", status="NEEDS_INFO", policy_version="V4",
        field_definitions=[nc.PolicyFieldDefinition(field_id="access_blocked", prompt="Is access blocked?", type="boolean")],
        policy_answers={"access_blocked": False, "affected_sites": 0, "ratio": 1.5, "landmark": "Library"},
        field_errors=[nc.PolicyFieldError(field_id="affected_sites", code="invalid")])
    restored = nc.DraftSessionResponse.model_validate_json(draft.model_dump_json())
    assert restored.policy_answers["access_blocked"] is False
    assert type(restored.policy_answers["affected_sites"]) is int
    assert restored.policy_answers["affected_sites"] == 0
    assert type(restored.policy_answers["ratio"]) is float
    # This schema transports answers; range/required validation comes in the evaluator phase.
    for answer in (None, [], {}, float("nan"), float("inf")):
        with pytest.raises(ValidationError):
            nc.DraftSessionResponse(draft_id="d1", status="NEEDS_INFO", policy_answers={"landmark": answer})


@pytest.mark.parametrize("kind,constraint", [("integer", "1..100"), ("enum", "single|street|area|district"), ("text", ""), ("boolean", "")])
def test_field_definition_shapes(kind, constraint):
    assert nc.PolicyFieldDefinition(field_id="example", prompt="Question", type=kind, constraint=constraint).constraint == constraint


@pytest.mark.parametrize("kind,constraint", [("integer", "100..1"), ("integer", "one..100"), ("integer", "1.5..2"), ("enum", ""), ("enum", "a|a"), ("enum", "a|"), ("boolean", "yes|no"), ("text", "1..2")])
def test_invalid_field_definitions_reject(kind, constraint):
    with pytest.raises(ValidationError):
        nc.PolicyFieldDefinition(field_id="example", prompt="Question", type=kind, constraint=constraint)


def test_decision_schema_preserves_review_and_identity_guards():
    data = dict(policy_version="V4", category_id="C060", department_id="D028", taluka="Nanded", sla_days=1,
                sensitive=True, identity_hiding=True, auto_resolution_allowed=False,
                requires_review=True, mask_identity=True, escalation_hours=[12, 6])
    decision = nc.PolicyDecision(**data)
    assert decision.escalation_hours == (12, 6)
    assert nc.PolicyDecision.model_validate_json(decision.model_dump_json()) == decision
    for patch in ({"requires_review": False}, {"mask_identity": False}, {"sla_days": 0}, {"sla_days": True},
                  {"escalation_hours": [12, 0]}, {"escalation_hours": [12]}, {"escalation_hours": [True, 6]},
                  {"evidence_mode": "ignore_photos"}, {"required_fields": ["landmark", "landmark"]}):
        with pytest.raises(ValidationError):
            nc.PolicyDecision(**{**data, **patch})
    assert nc.PolicyDecision(**{**data, "sensitive": False, "identity_hiding": False, "mask_identity": False}).requires_review


def test_schema_generation_uses_string_ids_and_keeps_lifecycle_enum():
    schema = nc.DraftCard.model_json_schema()
    category = schema["properties"]["category_id"]["anyOf"][0]
    assert category["type"] == "string" and category["pattern"] == r"^C[0-9]{3}$"
    assert "CategoryCode" not in schema.get("$defs", {})
    assert nc.DraftStatus.AWAITING_CONFIRM.value == "AWAITING_CONFIRM"
    assert TypeAdapter(nc.DepartmentId).validate_python("D028") == "D028"
