"""Grounded Intake Agent tools. Mutations persist typed fields; privacy locks stay deterministic."""

from __future__ import annotations

import re
from typing import Any

from nivaran_catalog.pii_scrubber import embedding_text, scrub_text
from nivaran_catalog.safety_tripwire import alleges_misconduct, upgrade_category
from nivaran_catalog.talukas import (
    TALUKA_DEVANAGARI_ALIASES,
    TALUKA_NAMES,
    grounded_taluka,
    taluka_id_for_name,
    taluka_name_for_id,
)
from nivaran_contracts import PrivacyMode, Urgency

from domain.classify import normalize_landmark_proximity, owning_department
from domain.intake_catalog import IntakeCatalog, load_intake_catalog, resolve_taluka_query
from domain.records import DraftRecord
from security import new_relay_alias

SENSITIVE_CATEGORY_IDS = frozenset({"C010", "C017", "C018", "C026", "C030"})
_PIPE_ASSET = re.compile(r"\b(?:pipeline|water main|water pipe)\b|पा[इई]प", re.I)
_PIPE_FAULT = re.compile(r"\b(?:leak\w*|burst)\b|गळत|गळती|लीक|रिसाव|फट|फुट", re.I)
_ROAD_FAULT = re.compile(r"\b(?:potholes?|road damage|damaged road|collapsed road|damaged footpath|broken sidewalk)\b|खड्ड|सड़क टूट|रस्ता खराब", re.I)
_LITTER = re.compile(r"\b(?:garbage|litter|rubbish)\b.{0,45}\b(?:piled up|dumped|accumulated)\b", re.I)
_OTHER_SERVICE = re.compile(r"\b(?:ration|pds|fair price shop|kerosene|land record|mutation|satbara)\b|राशन|रेशन|फेरफार", re.I)

_GENERIC_TALUKA_SUFFIXES = (
    " district",
    " taluka",
    " city",
    " town",
    " area",
    " maharashtra",
    " जिला",
    " जिल्हा",
    " तालुका",
    " शहर",
)


def is_bare_taluka(value: str | None, taluka: str | None = None) -> bool:
    text = (value or "").strip()
    if not text:
        return True
    cleaned = re.sub(r"[,.\s]+", " ", text).strip().casefold()
    for suffix in _GENERIC_TALUKA_SUFFIXES:
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()
    if not cleaned:
        return True
    names = {n.casefold() for n in TALUKA_NAMES}
    for aliases in TALUKA_DEVANAGARI_ALIASES.values():
        for alias in aliases:
            names.add(alias.casefold())
    if taluka:
        names.add(taluka.strip().casefold())
    return cleaned in names


_UNCERTAIN_SPOT = re.compile(
    r"\b(?:unclear|unknown|unnamed|unspecified|unconfirmed|unidentified|not sure|not provided|not mentioned|"
    r"not specified|name not known|details pending|tbd|n/a|don't know)\b"
    r"|(?:अस्पष्ट|अज्ञात|नाम पता नहीं|नाम नहीं बताया|नाव माहित नाही|नाव माहीत नाही)",
    re.IGNORECASE,
)
_GENERIC_SPOT_WORDS = frozenset("""
    a an the some near nearby around by outside opposite next to at in on locality area location site spot
    hospital clinic school temple mosque church station road street lane building house market chowk junction
    bus stand stop bridge ward village town city district taluka general government public main
    के पास केजवळ जवळ नजदीक नज़दीक आसपास एक किसी कोई अस्पताल हॉस्पिटल दवाखाना रुग्णालय शाळा स्कूल
    मंदिर चौक रोड सड़क रस्ता गल्ली बस स्टैंड स्थान जगह परिसर हॉस्पिटलजवळ
""".split())


def is_usable_manual_spot(value: str | None, taluka: str | None = None) -> bool:
    if (is_bare_taluka(value, taluka) or not value or _UNCERTAIN_SPOT.search(value)
        or value.strip().startswith("GPS pin (")):
        return False
    parts = [part.strip() for part in re.split(r"[,;]", value) if part.strip()]
    if len(parts) > 1 and is_bare_taluka(parts[-1], taluka):
        parts.pop()
    words = re.sub(r"[,.;:()]+", " ", " ".join(parts)).casefold().split()
    return any(word not in _GENERIC_SPOT_WORDS and any(ch.isalnum() for ch in word) for word in words)


def spot_appears_in_report(value: str, report: str | None) -> bool:
    from domain.place_match import place_was_said

    return place_was_said(value, normalize_landmark_proximity(report or ""))


def has_verified_gps(draft: DraftRecord) -> bool:
    from domain.location_geo import inside_nanded

    return (draft.latitude is not None and draft.longitude is not None
            and inside_nanded(draft.latitude, draft.longitude))


def compose_locality(
    address: str | None,
    nearby_landmark: str | None,
    taluka: str | None = None,
) -> str | None:
    parts: list[str] = []
    for value in (address, nearby_landmark):
        text = (value or "").strip()
        if not is_usable_manual_spot(text, taluka):
            continue
        folded = text.casefold()
        if any(folded == p.casefold() or folded in p.casefold() or p.casefold() in folded for p in parts):
            # Keep the longer, more specific phrasing.
            for idx, existing in enumerate(parts):
                if folded in existing.casefold() or existing.casefold() in folded:
                    if len(text) > len(existing):
                        parts[idx] = text
                    break
            continue
        parts.append(text)
    composed = ", ".join(parts) if parts else None
    taluka_text = (taluka or "").strip()
    if composed and taluka_text:
        components = {part.strip().casefold() for part in composed.split(",")}
        if taluka_text.casefold() not in components:
            return f"{composed}, {taluka_text}"
    return composed


def has_concrete_spot(draft: DraftRecord) -> bool:
    return (has_verified_gps(draft) and not draft.ext_metadata.get("gps_needs_address")) or any(
        is_usable_manual_spot(value, draft.broad_location_taluka)
        for value in (draft.address, draft.nearby_landmark, draft.broad_location_locality)
    )


def _persist_text(value: Any, *, limit: int = 160) -> str | None:
    text = scrub_text(str(value or "")).strip()
    if not text:
        return None
    return text[:limit]


def is_emergency_draft(draft: DraftRecord) -> bool:
    return bool(
        draft.sensitive
        or draft.identity_hiding
        or (draft.category_id in SENSITIVE_CATEGORY_IDS)
    )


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
                result = self.lookup_citizen_ticket(
                    str(args.get("receipt_id_or_hint") or args.get("query") or ""), draft.citizen_id,
                )
            elif name == "prepare_confirmation_card":
                result = self.prepare_confirmation_card(draft)
            elif name == "request_current_location":
                result = self.request_current_location(draft, str(args.get("reason") or ""))
            elif name == "request_supporting_images":
                result = self.request_supporting_images(
                    draft,
                    str(args.get("reason") or ""),
                    int(args.get("max_files") or 3),
                )
            else:
                result = {"error": f"unknown_tool:{name}"}
        except Exception as exc:  # noqa: BLE001 - tool errors stay in-band
            result = {"error": str(exc)}
        self.log.append({"tool": name, "arguments": arguments, "result": result})
        return result

    def search_category_catalog(self, query: str, limit: int = 5) -> dict[str, Any]:
        hits = self.catalog.search(query, limit=limit)
        return {"results": hits[: max(limit, 5)]}

    def resolve_taluka(self, query: str) -> dict[str, Any]:
        return resolve_taluka_query(query, self.catalog)

    def lookup_citizen_ticket(self, receipt_id_or_hint: str, citizen_id: str | None = None) -> dict[str, Any]:
        hint = (receipt_id_or_hint or "").upper().replace("#", "")
        match = re.search(r"GRV-\d{4}-\d{6}", hint)
        if not match:
            return {"found": False, "reason": "need_grv_id"}
        gid = match.group(0)
        if not citizen_id:
            return {"found": False, "reason": "track_with_private_receipt"}
        record = self.repo.get_grievance(gid)
        if record is None or record.citizen_id != citizen_id:
            return {"found": False, "reason": "track_with_private_receipt"}
        return {
            "found": True,
            "grievance_id": record.grievance_id,
            "status": record.status.value if hasattr(record.status, "value") else record.status,
            "category_id": record.category_id,
            "taluka": record.broad_location_taluka,
            "taluka_id": getattr(record, "taluka_id", None),
        }

    def start_replacement_issue(self, draft: DraftRecord, *, turn: str, same_place: bool) -> None:
        """Drop details of the earlier issue when the citizen replaces it.

        Protected drafts are left alone, so a wrong model signal cannot remove
        a safety report or a corruption allegation.
        """
        if is_emergency_draft(draft) or draft.ext_metadata.get("misconduct"):
            return
        draft.scrubbed_text = turn
        draft.scrubbed_summary = turn[:500]
        draft.ext_metadata.pop("clean_summary", None)
        draft.secondary_category_ids = []
        draft.is_compound = draft.joint_work_order = False
        draft.urgency = Urgency.MEDIUM
        if same_place:
            return
        # The taluka is kept; the exact spot belonged to the other issue.
        draft.address = draft.nearby_landmark = draft.broad_location_locality = None
        draft.latitude = draft.longitude = draft.location_source = None
        for key in ("gps_address", "gps_needs_address", "google_suggestion_available", "accuracy_meters"):
            draft.ext_metadata.pop(key, None)

    def update_draft(self, draft: DraftRecord, patch: dict[str, Any]) -> dict[str, Any]:
        previous_taluka = draft.broad_location_taluka
        previous_taluka_id = draft.taluka_id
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
        if patch.get("images_skipped") is True:
            draft.images_skipped = True
        if patch.get("urgency"):
            try:
                draft.urgency = Urgency(str(patch["urgency"]).upper())
            except ValueError:
                pass
        if patch.get("clean_summary"):
            draft.scrubbed_summary = scrub_text(str(patch["clean_summary"]))[:500]
            draft.ext_metadata["clean_summary"] = draft.scrubbed_summary

        category_id = patch.get("primary_category_id") or patch.get("category_id")
        if category_id:
            upgraded, _ = upgrade_category(str(category_id), draft.scrubbed_text)
            source = draft.scrubbed_text or ""
            if (upgraded in {"C001", "C002"} and _PIPE_ASSET.search(source)
                and _PIPE_FAULT.search(source) and not _ROAD_FAULT.search(source)):
                upgraded = "C003"
            elif upgraded in {"C014", "C025"} and _LITTER.search(source) and not _OTHER_SERVICE.search(source):
                upgraded = "C007"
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
            kept: list[str] = []
            for raw in secondary:
                sid = str(raw)
                if sid == draft.category_id:
                    continue
                if self.catalog.get(sid) and sid not in kept:
                    kept.append(sid)
            draft.secondary_category_ids = kept
            self._apply_ownership(draft)

        taluka_id = patch.get("taluka_id")
        taluka_name = patch.get("taluka") or patch.get("broad_location_taluka")
        raw_taluka = str(taluka_id or taluka_name or "").strip()
        if raw_taluka:
            if raw_taluka.upper().startswith("T") and raw_taluka[1:].isdigit():
                taluka_id = raw_taluka.upper()
                taluka_name = taluka_name_for_id(taluka_id) or self.catalog.taluka_name(taluka_id)
            resolved = resolve_taluka_query(str(taluka_name or raw_taluka), self.catalog)
            if resolved["status"] == "MATCHED":
                name = resolved["canonical_name"]
                if has_verified_gps(draft) and draft.broad_location_taluka:
                    name = draft.broad_location_taluka
                else:
                    # A proposed ID needs grounding in the citizen's text or a saved manual selection.
                    source = resolve_taluka_query(draft.scrubbed_text or "", self.catalog)
                    name = (grounded_taluka(name, draft.scrubbed_text)
                            if source["status"] == "MATCHED" else draft.broad_location_taluka)
                if name:
                    draft.broad_location_taluka = name
                    draft.taluka_id = self.catalog.taluka_id(name)
                    if "needs_location_triage" not in patch:
                        draft.needs_location_triage = False
            elif patch.get("needs_location_triage") or raw_taluka.upper() in {"NULL", "NONE", "UNKNOWN"}:
                draft.broad_location_taluka = None
                draft.taluka_id = None
        elif "taluka_id" in patch and patch.get("taluka_id") in {None, "", "NULL"}:
            draft.broad_location_taluka = None
            draft.taluka_id = None

        address_provided = "address" in patch
        landmark_provided = "nearby_landmark" in patch
        locality_provided = "locality" in patch or "broad_location_locality" in patch
        taluka_changed = bool(
            (previous_taluka and draft.broad_location_taluka and draft.broad_location_taluka != previous_taluka)
            or (previous_taluka_id and draft.taluka_id and draft.taluka_id != previous_taluka_id)
        )
        if taluka_changed and not (address_provided or landmark_provided or locality_provided):
            draft.address = None
            draft.nearby_landmark = None
            draft.broad_location_locality = None
        if address_provided:
            candidate = _persist_text(patch.get("address"))
            draft.address = candidate if is_usable_manual_spot(candidate, draft.broad_location_taluka) else None
        if landmark_provided:
            candidate = _persist_text(patch.get("nearby_landmark"))
            draft.nearby_landmark = (
                candidate if is_usable_manual_spot(candidate, draft.broad_location_taluka) else None
            )
        if locality_provided and not address_provided and not draft.address:
            # Persist a single location string the agent wrote; do not regex-split it.
            candidate = _persist_text(patch.get("locality") or patch.get("broad_location_locality"))
            if is_usable_manual_spot(candidate, draft.broad_location_taluka):
                draft.address = candidate
        if draft.address or draft.nearby_landmark:
            if draft.latitude is not None and draft.longitude is not None:
                draft.location_source = "GPS_AND_MANUAL"
            elif not draft.location_source:
                draft.location_source = "MANUAL"
        composed = compose_locality(draft.address, draft.nearby_landmark, draft.broad_location_taluka)
        if composed:
            draft.broad_location_locality = composed
        elif address_provided or landmark_provided or locality_provided:
            draft.broad_location_locality = None

        if draft.sensitive or draft.identity_hiding or draft.category_id in SENSITIVE_CATEGORY_IDS:
            draft.privacy_mode = PrivacyMode.MASKED_RELAY
            draft.anon_relay_token = draft.anon_relay_token or new_relay_alias()
            draft.sensitive = True if draft.category_id in SENSITIVE_CATEGORY_IDS else draft.sensitive

        source = patch.get("embedding_text") or draft.scrubbed_text
        draft.ext_metadata["embedding_text"] = embedding_text(scrub_text(source or ""))
        draft.ext_metadata["address"] = draft.address
        draft.ext_metadata["nearby_landmark"] = draft.nearby_landmark
        return {
            "ok": True,
            "category_id": draft.category_id,
            "primary_category_id": draft.category_id,
            "secondary_category_ids": list(draft.secondary_category_ids),
            "taluka": draft.broad_location_taluka,
            "taluka_id": getattr(draft, "taluka_id", None) or taluka_id_for_name(draft.broad_location_taluka),
            "address": draft.address,
            "nearby_landmark": draft.nearby_landmark,
            "locality": draft.broad_location_locality,
            "urgency": draft.urgency.value,
            "needs_location_triage": draft.needs_location_triage,
            "location_confidence": draft.location_confidence,
            "intent": draft.intent,
        }

    def _apply_ownership(self, draft: DraftRecord) -> None:
        """Department, coordination and protection from every category on the draft."""
        cats = [c for c in map(self.catalog.get, [draft.category_id, *draft.secondary_category_ids]) if c]
        if not cats:
            return
        department, coordinate = owning_department(
            [c.category_id for c in cats], lambda cid: self.catalog.get(cid).department_id
        )
        draft.is_compound = coordinate
        draft.joint_work_order = coordinate
        draft.sensitive = draft.sensitive or any(c.sensitive for c in cats)
        draft.identity_hiding = draft.identity_hiding or any(c.identity_hiding for c in cats)
        if alleges_misconduct(draft.scrubbed_text):
            draft.ext_metadata["misconduct"] = True
            draft.identity_hiding = True
            department = "D020"
        draft.responsible_department_id = department

    def missing_confirmation_fields(self, draft: DraftRecord) -> list[str]:
        missing: list[str] = []
        if not draft.category_id:
            missing.append("primary_category_id")
        emergency = is_emergency_draft(draft)
        triage = bool(draft.needs_location_triage)
        if not emergency and (
            draft.ext_metadata.get("ambiguous_taluka")
            or (not draft.taluka_id and not draft.broad_location_taluka and not triage)
        ):
            missing.append("taluka_id")
        if emergency:
            return missing
        if triage:
            if not has_concrete_spot(draft):
                missing.append("location_spot")
            return missing
        if not has_concrete_spot(draft):
            missing.append("location_spot")
        return missing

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

        cat = self.catalog.get(draft.category_id) if draft.category_id else None
        if cat is None:
            return {
                "ok": False,
                "status": "INCOMPLETE",
                "missing_fields": ["primary_category_id"],
                "reason": "unknown_category",
            }

        kept_secondary = [sid for sid in draft.secondary_category_ids if self.catalog.get(sid)]
        draft.secondary_category_ids = kept_secondary
        draft.sensitive = bool(cat.sensitive or draft.sensitive or draft.category_id in SENSITIVE_CATEGORY_IDS)
        draft.identity_hiding = bool(cat.identity_hiding or draft.identity_hiding)
        self._apply_ownership(draft)

        if draft.sensitive or draft.identity_hiding:
            draft.privacy_mode = PrivacyMode.MASKED_RELAY
            draft.anon_relay_token = draft.anon_relay_token or new_relay_alias()

        if draft.broad_location_taluka:
            resolved = resolve_taluka_query(draft.broad_location_taluka, self.catalog)
            if resolved["status"] != "MATCHED":
                draft.broad_location_taluka = None
                draft.taluka_id = None
            else:
                draft.taluka_id = resolved["taluka_id"]
                draft.broad_location_taluka = resolved["canonical_name"]
        elif draft.taluka_id:
            name = taluka_name_for_id(draft.taluka_id) or self.catalog.taluka_name(draft.taluka_id)
            if name:
                draft.broad_location_taluka = name

        composed = compose_locality(draft.address, draft.nearby_landmark, draft.broad_location_taluka)
        if composed or (draft.broad_location_locality or "").startswith("GPS pin ("):
            draft.broad_location_locality = composed

        missing = self.missing_confirmation_fields(draft)
        if missing:
            draft.status = draft.status  # lifecycle is owned by DraftService
            return {
                "ok": False,
                "status": "INCOMPLETE",
                "missing_fields": missing,
                "category_id": draft.category_id,
                "taluka_id": draft.taluka_id,
                "address": draft.address,
                "nearby_landmark": draft.nearby_landmark,
                "needs_location_triage": draft.needs_location_triage,
            }

        if not draft.broad_location_taluka:
            draft.needs_location_triage = True
            draft.location_confidence = "LOW"
            draft.taluka_id = None
        elif has_concrete_spot(draft) and (draft.address and draft.nearby_landmark or draft.latitude is not None):
            draft.location_confidence = draft.location_confidence or "HIGH"
        else:
            draft.location_confidence = draft.location_confidence or "MEDIUM"

        draft.ext_metadata["embedding_text"] = embedding_text(draft.scrubbed_text or "")
        draft.ext_metadata["address"] = draft.address
        draft.ext_metadata["nearby_landmark"] = draft.nearby_landmark
        draft.ext_metadata["policy_gate"] = {
            "category_id": draft.category_id,
            "privacy_mode": draft.privacy_mode.value,
            "is_compound": draft.is_compound,
            "tripwire_upgrade": tripped,
            "department_id": draft.responsible_department_id,
            "reason_hint": (
                "MISCONDUCT_ALLEGATION"
                if draft.ext_metadata.get("misconduct")
                else "MULTI_DEPT_COORDINATION"
                if draft.is_compound
                else ("POLICY_LOCK_SENSITIVE" if draft.sensitive or draft.identity_hiding else None)
            ),
        }
        return {
            "ok": True,
            "status": "READY",
            "missing_fields": [],
            "category_id": draft.category_id,
            "category_label": draft.category_label,
            "department_id": draft.responsible_department_id,
            "taluka": draft.broad_location_taluka,
            "taluka_id": getattr(draft, "taluka_id", None),
            "address": draft.address,
            "nearby_landmark": draft.nearby_landmark,
            "locality": draft.broad_location_locality,
            "latitude": draft.latitude,
            "longitude": draft.longitude,
            "location_source": draft.location_source,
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

    def request_current_location(self, draft: DraftRecord, reason: str = "") -> dict[str, Any]:
        if draft.intent in {
            "OUT_OF_JURISDICTION",
            "OUT_OF_SCOPE",
            "RESOLUTION_FEEDBACK",
            "STATUS_INQUIRY",
            "UNCLEAR_OR_NON_CIVIC",
        }:
            return {"ok": False, "reason": "not_a_filing_intent", "ui_action": None}
        if not draft.category_id:
            return {
                "ok": False,
                "reason": "identify_civic_issue_first",
                "ui_action": None,
                "instruction": "Understand and record the civic issue category before asking for location.",
            }
        missing = self.missing_confirmation_fields(draft)
        if not {"location_spot", "taluka_id"}.intersection(missing):
            return {"ok": True, "already_have_location": True, "ui_action": None}
        # Do NOT set draft.location_prompted mid-turn; GoalIntakeAgent persists it
        # in _finalize once this prompt is actually shown to the citizen.
        return {
            "ok": True,
            "reason": reason,
            "ui_action": {"type": "REQUEST_LOCATION", "allow_manual": True},
            "instruction": (
                "Location prompt is queued for the citizen. Stop calling more tools now and "
                "ask naturally in one short message to tap Share Current Location or type a landmark."
            ),
        }

    def request_supporting_images(
        self, draft: DraftRecord, reason: str = "", max_files: int = 3
    ) -> dict[str, Any]:
        if draft.intent in {
            "OUT_OF_JURISDICTION",
            "OUT_OF_SCOPE",
            "RESOLUTION_FEEDBACK",
            "STATUS_INQUIRY",
            "UNCLEAR_OR_NON_CIVIC",
        }:
            return {"ok": False, "reason": "not_a_filing_intent", "ui_action": None}
        if not draft.category_id:
            return {"ok": False, "reason": "identify_civic_issue_first", "ui_action": None}
        if is_emergency_draft(draft):
            return {"ok": True, "sensitive_skip": True, "ui_action": None}
        if self.missing_confirmation_fields(draft) or draft.needs_location_triage:
            return {
                "ok": False,
                "reason": "collect_location_before_photos",
                "ui_action": None,
                "instruction": "Collect the taluka and one concrete spot before offering optional photos.",
            }
        if draft.images_skipped or draft.ext_metadata.get("images_skipped"):
            return {"ok": True, "skipped": True, "ui_action": None}
        # Do NOT set draft.images_prompted mid-turn; GoalIntakeAgent persists it in _finalize.
        return {
            "ok": True,
            "optional": True,
            "reason": reason,
            "ui_action": {
                "type": "REQUEST_IMAGES",
                "optional": True,
                "max_files": max(1, min(int(max_files or 3), 3)),
                "accepted_types": ["image/jpeg", "image/png", "image/webp"],
            },
            "instruction": (
                "Optional photo prompt is queued for the citizen. Stop calling more tools now "
                "and ask once in the citizen's language if they'd like to attach up to 3 photos "
                "or tap Skip to review and submit. Do NOT say 'tap Confirm' yet."
            ),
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
        "description": (
            "Write structured draft fields. address and nearby_landmark are first-class; "
            "never bury them only in clean_summary. A taluka change clears stale address "
            "and landmark unless new values are provided in the same call."
        ),
        "parameters": {
            "draft_id": "string",
            "intent": "NEW_GRIEVANCE|RESOLUTION_FEEDBACK|STATUS_INQUIRY|DRAFT_CORRECTION|OUT_OF_JURISDICTION|OUT_OF_SCOPE|UNCLEAR_OR_NON_CIVIC",
            "primary_category_id": "ID from the current search_category_catalog results",
            "secondary_category_ids": "list[string]",
            "taluka_id": "T001-T016 or null",
            "address": "street, ward, colony, road, locality, or named spot",
            "nearby_landmark": "chowk, temple, school, bus stand, hospital, or other named spot",
            "urgency": "LOW|MEDIUM|HIGH|CRITICAL",
            "clean_summary": "string",
            "detected_language": "en|hi|mr|hinglish",
            "intake_confidence": "LOW|MEDIUM|HIGH",
            "location_confidence": "LOW|MEDIUM|HIGH",
            "needs_location_triage": "boolean",
            "images_skipped": "true only when the citizen explicitly declines an active photo offer",
            "replaces_previous_issue": "true only when the citizen withdraws the earlier issue and reports a different one",
            "same_place": "with replaces_previous_issue: true only when the citizen says it is at the same place",
        },
    },
    {
        "name": "lookup_citizen_ticket",
        "description": "Read-only privacy-safe lookup of an existing #GRV.",
        "parameters": {"receipt_id_or_hint": "string"},
    },
    {
        "name": "prepare_confirmation_card",
        "description": (
            "Contract check only. Returns status READY or INCOMPLETE with missing_fields. "
            "Does not write a citizen-facing question. Location is complete when taluka is known "
            "AND any one concrete spot exists: address, nearby_landmark, or GPS lat/lng. "
            "Do not require both a street and a landmark. Call this after required fields are filled "
            "or needs_location_triage / emergency fast-track applies. Photos are never required."
        ),
        "parameters": {"draft_id": "string"},
    },
    {
        "name": "request_current_location",
        "description": (
            "Offer location controls only for a known civic issue missing a taluka or a "
            "concrete spot. Ask for the missing details. The UI offers GPS and manual entry."
        ),
        "parameters": {"reason": "string"},
    },
    {
        "name": "request_supporting_images",
        "description": (
            "Offer optional supporting photos once after the issue and location are "
            "understood. Images are never mandatory. If the citizen skips or says no, "
            "record images_skipped in update_draft and call prepare_confirmation_card."
        ),
        "parameters": {"reason": "string", "max_files": "int"},
    },
]


__all__ = [
    "IntakeToolbox",
    "TOOL_SCHEMAS",
    "compose_locality",
    "has_concrete_spot",
    "is_bare_taluka",
    "SENSITIVE_CATEGORY_IDS",
    "is_emergency_draft",
]
