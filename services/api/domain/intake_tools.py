"""Grounded Intake Agent tools. All mutations go through deterministic invariants."""

from __future__ import annotations

import re
from typing import Any

from nivaran_catalog.pii_scrubber import embedding_text, scrub_text
from nivaran_catalog.safety_tripwire import upgrade_category
from nivaran_catalog.talukas import (
    TALUKA_DEVANAGARI_ALIASES,
    TALUKA_NAMES,
    taluka_id_for_name,
    taluka_name_for_id,
)
from nivaran_contracts import PrivacyMode, Urgency

from domain.fallback_classifier import (
    classify_all,
    compound_from_hits,
    extract_exact_place,
    policy_for,
    secondary_supported,
)
from domain.intake_catalog import IntakeCatalog, load_intake_catalog, resolve_taluka_query
from domain.records import DraftRecord
from security import new_relay_alias

_PII_MARKERS = ("[PHONE]", "[ID]", "[EMAIL]", "[PAN]", "[AADHAAR]", "[ADDR_REF]")
_COMPLAINT_TAIL = re.compile(
    r"\b(leak|leaking|since|yesterday|call me|my id|drinking water|not working)\b",
    re.IGNORECASE,
)


def _clean_locality(value: str | None) -> str | None:
    text = scrub_text(value or "").strip()
    if not text:
        return None
    for marker in _PII_MARKERS:
        text = text.replace(marker, " ")
    text = re.sub(r"\s+", " ", text).strip(" ,.;")
    for name in TALUKA_NAMES:
        text = re.sub(rf"\b{re.escape(name)}\b", " ", text, flags=re.IGNORECASE)
        for alias in TALUKA_DEVANAGARI_ALIASES.get(name, ()):
            text = text.replace(alias, " ")
    text = re.sub(r"\s+", " ", text).strip(" ,.;")
    if not text or len(text) > 80:
        text = (text or "")[:80].strip()
    if not text or _COMPLAINT_TAIL.search(text) and len(text.split()) > 6:
        extracted = extract_exact_place(value)
        return extracted
    return text or None


class IntakeToolbox:
    def __init__(self, repo, catalog: IntakeCatalog | None = None) -> None:
        self.repo = repo
        self.catalog = catalog or load_intake_catalog()
        self.log: list[dict[str, Any]] = []

    def call(self, name: str, arguments: dict[str, Any], draft: DraftRecord) -> dict[str, Any]:
        args = dict(arguments or {})
        try:
            if name == "search_category_catalog":
                result = self.search_category_catalog(str(args.get("query") or ""), int(args.get("limit") or 5))
            elif name == "resolve_taluka":
                result = self.resolve_taluka(str(args.get("query") or ""))
            elif name == "update_draft":
                patch = args.get("patch") if isinstance(args.get("patch"), dict) else args
                result = self.update_draft(draft, patch)
            elif name == "lookup_citizen_ticket":
                result = self.lookup_citizen_ticket(str(args.get("receipt_id_or_hint") or args.get("query") or ""))
            elif name == "prepare_confirmation_card":
                result = self.prepare_confirmation_card(draft)
            else:
                result = {"error": f"unknown_tool:{name}"}
        except Exception as exc:  # noqa: BLE001 - tool errors stay in-band
            result = {"error": str(exc)}
        self.log.append({"tool": name, "arguments": arguments, "result": result})
        return result

    def search_category_catalog(self, query: str, limit: int = 5) -> dict[str, Any]:
        hits = self.catalog.search(query, limit=limit)
        # Multi-hazard: also surface fallback keyword hits so compound cases are visible.
        extra = []
        for policy in classify_all(query):
            if policy.category_id not in {h["category_id"] for h in hits}:
                extra.append(
                    {
                        "category_id": policy.category_id,
                        "label": policy.category_label,
                        "department_id": policy.department_id,
                        "default_priority": policy.default_priority.value,
                        "is_sensitive_hint": bool(policy.sensitive or policy.identity_hiding),
                    }
                )
        return {"results": (hits + extra)[: max(limit, 5)]}

    def resolve_taluka(self, query: str) -> dict[str, Any]:
        return resolve_taluka_query(query, self.catalog)

    def lookup_citizen_ticket(self, receipt_id_or_hint: str) -> dict[str, Any]:
        hint = (receipt_id_or_hint or "").upper().replace("#", "")
        match = re.search(r"GRV-\d{4}-\d{6}", hint)
        if not match:
            return {"found": False, "reason": "need_grv_id"}
        gid = match.group(0)
        record = self.repo.get_grievance(gid)
        if record is None:
            return {"found": False, "grievance_id": gid}
        return {
            "found": True,
            "grievance_id": record.grievance_id,
            "status": record.status.value if hasattr(record.status, "value") else record.status,
            "category_id": record.category_id,
            "taluka": record.broad_location_taluka,
            "locality": record.broad_location_locality,
        }

    def update_draft(self, draft: DraftRecord, patch: dict[str, Any]) -> dict[str, Any]:
        previous_taluka = draft.broad_location_taluka
        if "intent" in patch and patch["intent"]:
            draft.intent = str(patch["intent"])
        if patch.get("detected_language"):
            draft.detected_language = str(patch["detected_language"])
        if patch.get("intake_confidence"):
            draft.intake_confidence = str(patch["intake_confidence"])
        if patch.get("location_confidence"):
            draft.location_confidence = str(patch["location_confidence"])
        if "needs_location_triage" in patch:
            draft.needs_location_triage = bool(patch["needs_location_triage"])
        if patch.get("urgency"):
            try:
                draft.urgency = Urgency(str(patch["urgency"]).upper())
            except ValueError:
                pass
        if patch.get("clean_summary"):
            draft.scrubbed_summary = scrub_text(str(patch["clean_summary"]))[:500]

        category_id = patch.get("primary_category_id") or patch.get("category_id")
        if category_id:
            upgraded, _ = upgrade_category(str(category_id), draft.scrubbed_text)
            cat = self.catalog.get(upgraded)
            if cat:
                draft.category_id = cat.category_id
                draft.category_label = cat.label
                draft.responsible_department_id = cat.department_id
                draft.sensitive = cat.sensitive
                draft.identity_hiding = cat.identity_hiding
                if not patch.get("urgency"):
                    try:
                        draft.urgency = Urgency(str(cat.default_priority).upper())
                    except ValueError:
                        pass

        secondary = patch.get("secondary_category_ids")
        if isinstance(secondary, list):
            draft.secondary_category_ids = [
                str(x)
                for x in secondary
                if self.catalog.get(str(x))
                and secondary_supported(str(x), draft.scrubbed_text, draft.category_id)
            ]

        taluka_id = patch.get("taluka_id")
        taluka_name = patch.get("taluka") or patch.get("broad_location_taluka")
        raw_taluka = str(taluka_id or taluka_name or "").strip()
        if raw_taluka:
            if raw_taluka.upper().startswith("T") and raw_taluka[1:].isdigit():
                taluka_id = raw_taluka.upper()
                taluka_name = taluka_name_for_id(taluka_id) or self.catalog.taluka_name(taluka_id)
            resolved = resolve_taluka_query(str(taluka_name or raw_taluka), self.catalog)
            if resolved["status"] == "MATCHED":
                draft.broad_location_taluka = resolved["canonical_name"]
                draft.taluka_id = resolved["taluka_id"]
                draft.needs_location_triage = False
            elif patch.get("needs_location_triage") or raw_taluka.upper() in {"NULL", "NONE", "UNKNOWN"}:
                draft.broad_location_taluka = None
                draft.taluka_id = None

        locality_provided = "locality" in patch or "broad_location_locality" in patch
        if previous_taluka and draft.broad_location_taluka and draft.broad_location_taluka != previous_taluka:
            if not locality_provided:
                draft.broad_location_locality = None
        if locality_provided:
            draft.broad_location_locality = _clean_locality(
                patch.get("locality") or patch.get("broad_location_locality")
            )

        source = patch.get("embedding_text") or draft.scrubbed_text
        draft.ext_metadata["embedding_text"] = embedding_text(scrub_text(source))
        return {
            "ok": True,
            "category_id": draft.category_id,
            "taluka": draft.broad_location_taluka,
            "taluka_id": getattr(draft, "taluka_id", None) or taluka_id_for_name(draft.broad_location_taluka),
            "locality": draft.broad_location_locality,
            "intent": draft.intent,
        }

    def prepare_confirmation_card(self, draft: DraftRecord) -> dict[str, Any]:
        upgraded, tripped = upgrade_category(draft.category_id, draft.scrubbed_text)
        if upgraded and upgraded != draft.category_id:
            cat = self.catalog.get(upgraded)
            if cat:
                draft.category_id = cat.category_id
                draft.category_label = cat.label
                draft.responsible_department_id = cat.department_id
                draft.sensitive = cat.sensitive
                draft.identity_hiding = cat.identity_hiding

        cat = self.catalog.get(draft.category_id)
        if cat is None:
            return {"ok": False, "reason": "unknown_category"}

        hits = []
        primary = policy_for(draft.category_id)
        if primary:
            hits.append(primary)
        kept_secondary = [
            sid for sid in draft.secondary_category_ids
            if secondary_supported(sid, draft.scrubbed_text, draft.category_id)
        ]
        draft.secondary_category_ids = kept_secondary
        for sid in kept_secondary:
            pol = policy_for(sid)
            if pol:
                hits.append(pol)
        if not kept_secondary:
            hits = classify_all(draft.scrubbed_text) or hits
        is_compound, secondary, joint = compound_from_hits(hits) if hits else (False, [], False)
        secondary = [
            sid for sid in secondary
            if secondary_supported(sid, draft.scrubbed_text, draft.category_id)
        ]
        if not secondary:
            is_compound, joint = False, False

        draft.is_compound = is_compound
        draft.secondary_category_ids = secondary
        draft.joint_work_order = joint
        draft.sensitive = bool(cat.sensitive or draft.sensitive)
        draft.identity_hiding = bool(cat.identity_hiding or draft.identity_hiding)
        if is_compound:
            draft.responsible_department_id = "D020"
        else:
            draft.responsible_department_id = cat.department_id

        if draft.sensitive or draft.identity_hiding:
            draft.privacy_mode = PrivacyMode.MASKED_RELAY
            draft.anon_relay_token = draft.anon_relay_token or new_relay_alias()

        if draft.broad_location_taluka:
            resolved = resolve_taluka_query(draft.broad_location_taluka, self.catalog)
            if resolved["status"] != "MATCHED":
                draft.broad_location_taluka = None
                draft.needs_location_triage = True
            else:
                draft.taluka_id = resolved["taluka_id"]
                draft.needs_location_triage = False
        if draft.broad_location_locality:
            draft.broad_location_locality = _clean_locality(draft.broad_location_locality)
        if not draft.broad_location_taluka:
            draft.needs_location_triage = True
            draft.location_confidence = "LOW"
            draft.taluka_id = None
        elif draft.broad_location_locality:
            draft.location_confidence = "HIGH"
        else:
            draft.location_confidence = "MEDIUM"

        draft.ext_metadata["embedding_text"] = embedding_text(draft.scrubbed_text)
        draft.ext_metadata["policy_gate"] = {
            "category_id": draft.category_id,
            "privacy_mode": draft.privacy_mode.value,
            "is_compound": draft.is_compound,
            "tripwire_upgrade": tripped,
            "department_id": draft.responsible_department_id,
            "reason_hint": (
                "MULTI_DEPT_COORDINATION"
                if draft.is_compound
                else ("POLICY_LOCK_SENSITIVE" if draft.sensitive or draft.identity_hiding else None)
            ),
        }
        return {
            "ok": True,
            "category_id": draft.category_id,
            "category_label": draft.category_label,
            "department_id": draft.responsible_department_id,
            "taluka": draft.broad_location_taluka,
            "taluka_id": getattr(draft, "taluka_id", None),
            "locality": draft.broad_location_locality,
            "urgency": draft.urgency.value,
            "privacy_mode": draft.privacy_mode.value,
            "anon_relay_token": draft.anon_relay_token,
            "is_compound": draft.is_compound,
            "secondary_category_ids": list(draft.secondary_category_ids),
            "joint_work_order": draft.joint_work_order,
            "needs_location_triage": draft.needs_location_triage,
            "location_confidence": draft.location_confidence,
            "sensitive": draft.sensitive,
        }


TOOL_SCHEMAS = [
    {
        "name": "search_category_catalog",
        "description": "Search live C001-C030 categories. Use for primary and secondary hazards.",
        "parameters": {"query": "string", "limit": "int"},
    },
    {
        "name": "resolve_taluka",
        "description": "Resolve a taluka name in EN/HI/MR/Hinglish against T001-T016.",
        "parameters": {"query": "string"},
    },
    {
        "name": "update_draft",
        "description": "Patch structured draft fields. Taluka changes clear stale locality unless a new locality is given.",
        "parameters": {"draft_id": "string", "patch": "object"},
    },
    {
        "name": "lookup_citizen_ticket",
        "description": "Read-only privacy-safe lookup of an existing #GRV.",
        "parameters": {"receipt_id_or_hint": "string"},
    },
    {
        "name": "prepare_confirmation_card",
        "description": "Run the deterministic policy gate and return the confirmation card.",
        "parameters": {"draft_id": "string"},
    },
]


__all__ = ["IntakeToolbox", "TOOL_SCHEMAS"]
