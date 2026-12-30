"""Shared draft policy projection; original intake/location safeguards remain."""

from dataclasses import asdict

from nivaran_catalog import live_policy
from nivaran_catalog.pii_scrubber import scrub_text
from nivaran_contracts import PrivacyMode
from security import new_relay_alias


def clean_answers(engine, answers):
    definitions = {r["field_id"]: r for r in engine.document["files"]["fields.csv"]}
    if set(answers) - set(definitions):
        raise ValueError("Answer field is not defined by the active policy")
    return {
        key: scrub_text(value)
        if isinstance(value, str) and definitions[key]["type"] == "text"
        else value
        for key, value in answers.items()
    }


def apply(draft, engine):
    if engine is None or not draft.category_id:
        return None
    meta = draft.ext_metadata
    answers = dict(meta.get("policy_answers") or {})
    # Known transport supplies a default, never a claim of authorized delivery.
    definition = next(
        (
            f
            for f in engine.document["files"]["fields.csv"]
            if f["field_id"] == "channel"
        ),
        None,
    )
    if definition and definition["type"] == "enum" and "channel" not in answers:
        protected = (
            draft.sensitive
            or draft.identity_hiding
            or draft.privacy_mode == PrivacyMode.MASKED_RELAY
        )
        if draft.channel == "EMAIL" and not protected:
            check = asdict(draft)
            check.update(status=None, submitted_at=draft.created_at)
            protected = live_policy.assess(engine, check).mask_identity
        default = "email" if draft.channel == "EMAIL" and not protected else "portal"
        if default in definition.get("constraint", "").split("|"):
            answers["channel"] = default
            meta.setdefault("policy_answer_defaults", {})["channel"] = default
    if "landmark" not in answers and draft.nearby_landmark:
        answers["landmark"] = scrub_text(draft.nearby_landmark)
    meta["policy_answers"] = answers
    row = asdict(draft)
    row["status"] = None
    row["submitted_at"] = draft.created_at
    result = live_policy.assess(engine, row)
    draft.responsible_department_id = result.department_id
    category = next(
        r
        for r in engine.document["files"]["grievance_category_master.csv"]
        if r["category_id"] == draft.category_id
    )
    draft.category_label = category["category"] + " / " + category["subcategory"]
    draft.sensitive, draft.identity_hiding = result.sensitive, result.identity_hiding
    draft.privacy_mode = PrivacyMode(result.privacy_mode)
    if result.mask_identity:
        draft.anon_relay_token = draft.anon_relay_token or new_relay_alias()
        meta.pop("google_suggestion_available", None)
    meta["policy_version"] = engine.version
    meta["policy_decision"] = result.model_dump(mode="json")
    return result
