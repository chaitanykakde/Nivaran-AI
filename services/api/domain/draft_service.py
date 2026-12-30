"""Draft lifecycle service: start -> reply -> (edit) -> confirm -> status -> feedback.

Owns the deterministic state machine, token issuance (hash-at-rest), the privacy
rule hierarchy, and the SQS handoff. No LLM is involved in Part 1.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

from nivaran_catalog.safety_tripwire import alleges_misconduct
from nivaran_catalog.sentiment import classify_sentiment
from nivaran_contracts import (
    AI_SYSTEM_ACTOR,
    AiSystemAuditPayload,
    ConfirmCommitResponse,
    DraftCard,
    DraftSessionResponse,
    DraftStatus,
    EditRequest,
    FeedbackDecision,
    FeedbackRequest,
    FeedbackResponse,
    GrievanceStatus,
    GrievanceStatusResponse,
    PrivacyMode,
    ReplyRequest,
    StartSessionRequest,
    Urgency,
    generate_token,
    hash_token,
)
from nivaran_contracts.i18n import detect_intake_language, detect_lang, tr
from nivaran_contracts.validation import validate_complaint_text

from config import Settings, settings as default_settings
from security import new_relay_alias, scrub
from .case_view import build_progress, explain
from .intake_confirmation import FILED, approval_language, citizen_approved, review_message
from .category_labels import label_for
from .classify import (
    LOW_CONFIDENCE_CATEGORIES,
    classify,
    classify_all,
    compound_from_hits,
    extract_exact_place,
    extract_taluka,
)
from .intent import detect_intent, has_new_fault, wants_file_anyway
from .publisher import Publisher
from .records import AttachmentRecord, AuditRecord, DraftRecord, GrievanceRecord


def _string_fields(values) -> list[str]:
    out: list[str] = []
    for item in values or []:
        if isinstance(item, (list, tuple)):
            for nested in _string_fields(item):
                if nested not in out:
                    out.append(nested)
            continue
        text = str(item).strip()
        if text and text not in out:
            out.append(text)
    return out
from .repository import Repository

_PHOTO_SKIP_PHRASES = frozenset({
    "no",
    "nahi",
    "nahin",
    "skip",
    "no photo",
    "no photos",
    "no photo, submit",
    "skip photo",
    "नको",
    "नाही",
    "नहीं",
    "फोटो नको",
    "फोटो नहीं",
    "no thanks",
    "skip photos",
})
_DISPUTE_ALLOWED = frozenset({
    GrievanceStatus.RESOLVED,
    GrievanceStatus.RESOLVED_PENDING_ACK,
    GrievanceStatus.PARTIALLY_RESOLVED,
})


class DraftServiceError(Exception):
    """Raised for invalid lifecycle transitions (mapped to HTTP 4xx by routers)."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


class DraftService:
    def __init__(
        self,
        repo: Repository,
        publisher: Publisher,
        settings: Settings | None = None,
        classifier=None,
        taluka_resolver=None,
        intake_agent=None,
        policy_loader=None,
    ) -> None:
        self._repo = repo
        self._publisher = publisher
        self._settings = settings or default_settings
        self._classifier = classifier
        self._taluka_resolver = taluka_resolver
        self._intake_agent = intake_agent
        self._confirm_cache: dict[str, ConfirmCommitResponse] = {}
        from nivaran_catalog.live_policy import current
        self._policy_loader = policy_loader or current

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def _audit(self, action: str, *, draft_id=None, grievance_id=None, scrubbed_input=None, model_meta=None) -> None:
        payload = AiSystemAuditPayload(
            actor=AI_SYSTEM_ACTOR,
            action=action,
            draft_id=draft_id,
            grievance_id=grievance_id,
            scrubbed_input=scrubbed_input,
            model_meta=model_meta or {},
        )
        self._repo.add_audit(
            AuditRecord(
                actor=payload.actor,
                action=payload.action,
                draft_id=payload.draft_id,
                grievance_id=payload.grievance_id,
                scrubbed_input=payload.scrubbed_input,
                model_meta=payload.model_meta,
                created_at=payload.created_at,
            )
        )

    def _audit_intake_turn(self, action: str, draft: DraftRecord) -> None:
        # Model replies can echo identifying details. Only explicitly reviewed
        # generic text can be copied into the anonymous transparency projection.
        approved_replies = {
            "Please share a little more detail.",
            "Please describe the civic issue in Nanded district so I can help.",
            "Please share the missing details so I can prepare the complaint.",
        }
        reply = draft.pending_questions[0] if draft.pending_questions else None
        self._audit(
            action, draft_id=draft.draft_id, scrubbed_input=draft.scrubbed_summary,
            model_meta={"intake_decision":str(draft.status.value),
                        "public_reply":reply if reply in approved_replies else None,
                        "public_explanation":draft.ext_metadata.pop("public_intake_explanation",[]) },
        )

    @staticmethod
    def _resolve_privacy(
        *, sensitive: bool, identity_hiding: bool, privacy_requested: bool, is_authenticated: bool
    ) -> tuple[PrivacyMode, str | None]:
        if sensitive or identity_hiding or privacy_requested:
            return PrivacyMode.MASKED_RELAY, new_relay_alias()
        if is_authenticated:
            return PrivacyMode.IDENTIFIED, None
        return PrivacyMode.ANONYMOUS, None

    def _location_confidence(self, draft: DraftRecord) -> str:
        if draft.needs_location_triage or not draft.broad_location_taluka:
            return "LOW"
        if draft.broad_location_taluka and draft.broad_location_locality:
            return "HIGH"
        return "MEDIUM"

    def _recompute_slots(self, draft: DraftRecord, *, latest_text: str = "") -> None:
        lang = draft.language_code
        draft.detected_language = draft.detected_language or lang
        draft.location_confidence = self._location_confidence(draft)

        if draft.intent == "RESOLUTION_FEEDBACK":
            draft.missing_fields = ["intent"]
            draft.pending_questions = [tr("resolution_feedback", lang)]
            draft.status = DraftStatus.NEEDS_INFO
            draft.intake_confidence = "HIGH"
            return
        if draft.intent == "STATUS_INQUIRY":
            draft.missing_fields = ["intent"]
            draft.pending_questions = [tr("status_inquiry", lang)]
            draft.status = DraftStatus.NEEDS_INFO
            draft.intake_confidence = "HIGH"
            return

        if not draft.category_id:
            draft.missing_fields = ["description"]
            draft.pending_questions = [tr("describe", lang)]
            draft.status = DraftStatus.NEEDS_INFO
            draft.intake_confidence = "LOW"
            return

        draft.intake_confidence = "HIGH" if not draft.is_compound else "MEDIUM"
        missing: list[str] = []
        questions: list[str] = []

        taluka_attempts = int(draft.clarification_attempts.get("taluka", 0))
        waive_taluka = (
            not draft.broad_location_taluka
            and (
                taluka_attempts >= 1
                or wants_file_anyway(latest_text)
                or draft.needs_location_triage
            )
        )
        if waive_taluka:
            draft.needs_location_triage = True
            draft.location_confidence = "LOW"
        elif not draft.broad_location_taluka:
            missing.append("broad_location_taluka")
            questions.append(tr("taluka", lang))
            draft.taluka_prompted = True
            draft.clarification_attempts["taluka"] = taluka_attempts + 1

        from domain.intake_tools import has_concrete_spot

        if not has_concrete_spot(draft):
            missing.append("broad_location_locality")
            questions.append(tr("exact_place", lang))

        draft.missing_fields = missing
        draft.pending_questions = questions
        if missing:
            draft.status = DraftStatus.NEEDS_INFO
        else:
            draft.status = DraftStatus.AWAITING_CONFIRM
            draft.pending_questions = []

    def _run_agent_turn(self, draft: DraftRecord, raw_text: str) -> None:
        """PII-scrub, then let the goal-based agent reason with grounded tools."""
        result = scrub(raw_text)
        scrubbed = result.scrubbed_text
        draft.scrubbed_text = (
            f"{draft.scrubbed_text}\n{scrubbed}" if draft.scrubbed_text else scrubbed
        )
        # Keep the agent's own summary across turns; the transcript is only a fallback.
        draft.scrubbed_summary = draft.ext_metadata.get("clean_summary") or (draft.scrubbed_text or "")[:500]
        turn = self._intake_agent.run_turn(draft, scrubbed)
        dialogue = list(draft.ext_metadata.get("dialogue") or [])
        dialogue.append({"from": "citizen", "text": scrubbed[:400]})
        if turn.citizen_message:
            dialogue.append({"from": "assistant", "text": scrub(turn.citizen_message).scrubbed_text[:400]})
        draft.ext_metadata["dialogue"] = dialogue[-12:]
        draft.intent = turn.intent
        draft.fallback_reason = turn.fallback_reason or draft.fallback_reason
        prior_tools = list(draft.ext_metadata.get("agent_tools") or [])
        draft.ext_metadata["agent_tools"] = prior_tools + list(turn.tool_log)
        draft.ext_metadata["agent_reasoning"] = turn.reasoning
        draft.ext_metadata["fallback_reason"] = draft.fallback_reason
        draft.ext_metadata["address"] = draft.address
        draft.ext_metadata["nearby_landmark"] = draft.nearby_landmark
        draft.ext_metadata["latitude"] = draft.latitude
        draft.ext_metadata["longitude"] = draft.longitude
        draft.ext_metadata["location_source"] = draft.location_source
        draft.ext_metadata["location_prompted"] = draft.location_prompted
        draft.ext_metadata["images_prompted"] = draft.images_prompted
        draft.ext_metadata["images_skipped"] = draft.images_skipped
        self._apply_intake_turn(draft, turn)
        try:
            from pathlib import Path
            import sys

            agent_dir = str(Path(__file__).resolve().parents[2] / "intake-agent" / "app")
            if agent_dir not in sys.path:
                sys.path.insert(0, agent_dir)
            from observability import trace_intake

            draft.ext_metadata["langfuse_trace_url"] = trace_intake(
                draft.draft_id,
                draft.scrubbed_text or "",
                {
                    "intent": draft.intent,
                    "tool_count": len(turn.tool_log),
                    "policy_gate": draft.ext_metadata.get("policy_gate"),
                    "detected_language": draft.detected_language,
                    "intake_confidence": draft.intake_confidence,
                    "location_confidence": draft.location_confidence,
                },
                sensitive=bool(draft.sensitive or draft.identity_hiding),
            )
        except Exception:
            draft.ext_metadata["langfuse_trace_url"] = None

    @staticmethod
    def _apply_intake_turn(draft: DraftRecord, turn) -> None:
        draft.pending_questions = [turn.citizen_message] if turn.citizen_message else []
        draft.ext_metadata["ui_actions"] = list(turn.ui_actions)
        draft.missing_fields = _string_fields(turn.missing_fields)
        draft.status = DraftStatus.NEEDS_INFO
        if turn.intent == "NO_GRIEVANCE":
            draft.status = DraftStatus.EXPIRED
        elif turn.ready_for_confirm and draft.category_id:
            draft.status = DraftStatus.AWAITING_CONFIRM
            draft.missing_fields = []

    def _refresh_intake_stage(self, draft: DraftRecord) -> None:
        turn = self._intake_agent.review_draft(draft)
        self._apply_intake_turn(draft, turn)
        self._sync_location_meta(draft)

    def _apply_text(self, draft: DraftRecord, raw_text: str) -> str:
        """Scrub first, then intent, classify, taluka, and clause-bounded locality."""
        result = scrub(raw_text)
        scrubbed = result.scrubbed_text
        draft.scrubbed_text = (
            f"{draft.scrubbed_text}\n{scrubbed}" if draft.scrubbed_text else scrubbed
        )
        draft.scrubbed_summary = (draft.scrubbed_text or "")[:500]

        intent = detect_intent(scrubbed)
        if draft.intent in {"RESOLUTION_FEEDBACK", "STATUS_INQUIRY"} and not has_new_fault(scrubbed):
            # Location-only follow-ups must not convert a resolution update into a fault.
            draft.category_id = None
            return scrubbed
        if intent in {"RESOLUTION_FEEDBACK", "STATUS_INQUIRY"} and not has_new_fault(scrubbed):
            draft.intent = intent
            draft.category_id = None
            return scrubbed
        if intent == "NEW_GRIEVANCE" or has_new_fault(scrubbed):
            draft.intent = "NEW_GRIEVANCE"

        ok, _ = validate_complaint_text(draft.scrubbed_text)
        if not ok:
            draft.category_id = None
            return scrubbed

        policy = self._classifier(draft.scrubbed_text) if self._classifier else classify(draft.scrubbed_text)
        if policy is not None:
            from nivaran_catalog.category_canonicalize import canonical_category_id

            canon = canonical_category_id(draft.scrubbed_text, policy.category_id)
            if canon and canon != policy.category_id:
                from domain.classify import policy_for

                policy = policy_for(canon) or classify(draft.scrubbed_text) or policy
        if policy is None or policy.category_id in LOW_CONFIDENCE_CATEGORIES:
            draft.category_id = None
            return scrubbed

        hits = classify_all(draft.scrubbed_text)
        if policy.category_id not in {h.category_id for h in hits}:
            hits = [policy, *[h for h in hits if h.category_id != policy.category_id]]
        is_compound, secondary, joint = compound_from_hits(hits)
        draft.is_compound = is_compound
        draft.secondary_category_ids = secondary
        draft.joint_work_order = joint
        draft.category_id = policy.category_id
        draft.category_label = policy.category_label
        draft.responsible_department_id = "D020" if is_compound else policy.department_id
        draft.sensitive = draft.sensitive or policy.sensitive or any(h.sensitive for h in hits)
        draft.identity_hiding = draft.identity_hiding or policy.identity_hiding or any(
            h.identity_hiding for h in hits
        )
        if draft.urgency == Urgency.MEDIUM:
            draft.urgency = policy.default_priority

        previous_taluka = draft.broad_location_taluka
        turn_taluka = (
            self._taluka_resolver(scrubbed) if self._taluka_resolver else extract_taluka(scrubbed)
        ) or extract_taluka(scrubbed)
        accumulated_taluka = (
            self._taluka_resolver(draft.scrubbed_text)
            if self._taluka_resolver
            else extract_taluka(draft.scrubbed_text)
        ) or extract_taluka(draft.scrubbed_text)
        taluka = turn_taluka or accumulated_taluka
        if taluka:
            if previous_taluka and turn_taluka and turn_taluka != previous_taluka:
                draft.broad_location_taluka = turn_taluka
                replacement = extract_exact_place(scrubbed, turn_taluka)
                draft.broad_location_locality = replacement
            else:
                draft.broad_location_taluka = taluka

        turn_locality = extract_exact_place(scrubbed, draft.broad_location_taluka)
        if turn_locality:
            draft.broad_location_locality = turn_locality
        elif not draft.broad_location_locality:
            locality = extract_exact_place(draft.scrubbed_text, draft.broad_location_taluka)
            if locality:
                draft.broad_location_locality = locality
        if draft.broad_location_locality:
            draft.address = draft.address or draft.broad_location_locality
            draft.nearby_landmark = draft.nearby_landmark or draft.broad_location_locality
        if draft.broad_location_taluka and not draft.taluka_id:
            from nivaran_catalog.talukas import taluka_id_for_name

            draft.taluka_id = taluka_id_for_name(draft.broad_location_taluka)
        return scrubbed

    @staticmethod
    def _to_card(draft: DraftRecord) -> DraftCard:
        address = draft.address
        locality = draft.broad_location_locality
        # Older drafts stored a formatted coordinate placeholder in address fields.
        if address and address.startswith("GPS pin ("):
            address = None
        if locality and locality.startswith("GPS pin ("):
            locality = None
        return DraftCard(
            category_id=draft.category_id,
            category_label=draft.category_label or (label_for(draft.category_id) if draft.category_id else None),
            responsible_department_id=draft.responsible_department_id,
            broad_location_taluka=draft.broad_location_taluka,
            broad_location_locality=locality,
            address=address,
            address_from_gps=bool(address and address == draft.ext_metadata.get("gps_address")),
            nearby_landmark=draft.nearby_landmark,
            latitude=draft.latitude,
            longitude=draft.longitude,
            location_source=draft.location_source,
            urgency=draft.urgency,
            privacy_mode=draft.privacy_mode,
            anon_relay_token=draft.anon_relay_token,
            scrubbed_summary=draft.scrubbed_summary,
            detected_language=draft.detected_language,
            intake_confidence=draft.intake_confidence,
            location_confidence=draft.location_confidence,
            is_compound=draft.is_compound,
            secondary_category_ids=list(draft.secondary_category_ids),
        )

    def _to_response(self, draft: DraftRecord, *, stream_token: str | None = None) -> DraftSessionResponse:
        from .policy_intake import apply
        engine = self._policy_loader()
        previous_fields = set(draft.ext_metadata.get("policy_field_ids") or [])
        previous_prompts = set(draft.ext_metadata.get("policy_prompts") or [])
        base_missing = [f for f in draft.missing_fields if f not in previous_fields]
        base_ready = draft.status == DraftStatus.AWAITING_CONFIRM or (
            draft.ext_metadata.get("policy_base_ready") and not base_missing)
        decision = apply(draft, engine)
        if decision:
            draft.ext_metadata["policy_base_ready"] = bool(base_ready)
            followups = {error.field_id for error in decision.field_errors}
            prompts = [field.prompt for field in decision.field_definitions if field.field_id in followups]
            draft.ext_metadata["policy_field_ids"] = list(decision.required_fields)
            draft.ext_metadata["policy_prompts"] = prompts
            draft.missing_fields = list(dict.fromkeys([*base_missing,*[e.field_id for e in decision.field_errors]]))
            draft.pending_questions = [q for q in draft.pending_questions if q not in previous_prompts] + prompts
            if base_ready:
                draft.status = DraftStatus.AWAITING_CONFIRM if decision.answers_complete or draft.sensitive or draft.identity_hiding else DraftStatus.NEEDS_INFO
            self._repo.save_draft(draft)
        card = self._to_card(draft)
        questions = list(draft.pending_questions)
        message = (review_message(card, draft.detected_language or draft.language_code)
                   if draft.status == DraftStatus.AWAITING_CONFIRM else (questions[0] if questions else None))
        return DraftSessionResponse(
            draft_id=draft.draft_id,
            reminders=getattr(self._repo,"draft_reminders",lambda draft_id:[])(draft.draft_id),
            status=draft.status,
            loop_round=draft.loop_round,
            stream_token=stream_token,
            draft_card=card,
            questions=questions,
            missing_required_fields=_string_fields(draft.missing_fields),
            expires_at=draft.expires_at,
            detected_language=draft.detected_language,
            intake_confidence=draft.intake_confidence,
            location_confidence=draft.location_confidence,
            privacy_mode=draft.privacy_mode,
            needs_location_triage=draft.needs_location_triage,
            is_compound=draft.is_compound,
            intent=draft.intent,
            citizen_message=message,
            fallback_reason=draft.fallback_reason or draft.ext_metadata.get("fallback_reason"),
            langfuse_trace_url=draft.ext_metadata.get("langfuse_trace_url"),
            ui_actions=list(draft.ext_metadata.get("ui_actions") or []),
            attachments=self._attachment_payloads(draft.draft_id),
            policy_version=engine.version if engine else None,
            field_definitions=list(decision.field_definitions) if decision else [],
            policy_answers={k:v for k,v in draft.ext_metadata.get("policy_answers",{}).items() if v is not None} if decision else {},
            field_errors=list(decision.field_errors) if decision else [],
        )

    def _attachment_payloads(self, draft_id: str) -> list[dict]:
        rows = []
        lister = getattr(self._repo, "list_attachments_for_draft", None)
        if not callable(lister):
            return rows
        for item in lister(draft_id):
            rows.append(
                {
                    "id": item.id,
                    "mime_type": item.mime_type,
                    "size_bytes": item.size_bytes,
                    "preview_url": f"/api/attachments/{item.id}",
                }
            )
        return rows

    def policy_answers(self, draft, request):
        from .policy_intake import clean_answers
        engine = self._policy_loader()
        if engine is None:
            raise DraftServiceError("No managed policy is active",404)
        if draft.status in {DraftStatus.SUBMITTED,DraftStatus.EXPIRED,DraftStatus.EXPIRED_TEST}:
            raise DraftServiceError("Draft is no longer open",409)
        try:
            values = clean_answers(engine,request.policy_answers)
        except ValueError as exc:
            raise DraftServiceError(str(exc),422) from None
        draft.ext_metadata["policy_answers"] = {**draft.ext_metadata.get("policy_answers",{}),**values}
        self._repo.save_draft(draft)
        return self._to_response(draft)

    @staticmethod
    def _is_photo_skip(text: str) -> bool:
        cleaned = (text or "").strip().lower().rstrip(".!?।").rstrip()
        return cleaned in _PHOTO_SKIP_PHRASES

    def start_session(self, req: StartSessionRequest, *, citizen_id: str | None = None) -> DraftSessionResponse:
        idempotency_key = f"{req.channel.value}:{req.message_id}"
        existing = self._repo.get_draft_by_idempotency(idempotency_key)
        if existing is not None:
            if existing.citizen_id != citizen_id:
                raise DraftServiceError("Message ID already in use", 409)
            if req.draft_access_token:
                from nivaran_contracts import verify_token
                if not existing.stream_token_hash or not verify_token(req.draft_access_token,existing.stream_token_hash):
                    raise DraftServiceError("This message belongs to a different saved draft",403)
            return self._to_response(existing, stream_token=req.draft_access_token)

        now = self._now()
        raw_token = req.draft_access_token or generate_token()
        language = detect_intake_language(req.text, req.language_code)
        draft = DraftRecord(
            draft_id=str(uuid.uuid4()),
            channel=req.channel.value,
            idempotency_key=idempotency_key,
            citizen_id=citizen_id,
            status=DraftStatus.DRAFT,
            stream_token_hash=hash_token(raw_token),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(hours=self._settings.draft_ttl_hours),
            language_code=detect_lang(req.text, req.language_code),
            detected_language=language,
        )

        if self._intake_agent is not None:
            self._run_agent_turn(draft, req.text)
        else:
            self._apply_text(draft, req.text)
        privacy_mode, alias = self._resolve_privacy(
            sensitive=draft.sensitive,
            identity_hiding=draft.identity_hiding,
            privacy_requested=req.privacy_requested,
            is_authenticated=citizen_id is not None,
        )
        draft.privacy_mode = privacy_mode
        draft.anon_relay_token = alias
        if self._intake_agent is None:
            self._recompute_slots(draft, latest_text=req.text)

        try:
            self._repo.create_draft(draft)
        except Exception as exc:
            from psycopg.errors import UniqueViolation
            if not isinstance(exc,UniqueViolation):
                raise
            existing=self._repo.get_draft_by_idempotency(idempotency_key)
            from nivaran_contracts import verify_token
            if not existing or not req.draft_access_token or not verify_token(req.draft_access_token,existing.stream_token_hash or ""):
                raise DraftServiceError("A saved draft already uses this message. Please reopen it.",409) from None
            return self._to_response(existing,stream_token=req.draft_access_token)
        self._audit_intake_turn("draft.started", draft)
        return self._to_response(draft, stream_token=raw_token)

    def reply(self, draft: DraftRecord, req: ReplyRequest) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot accept replies", 409)
        if req.message_id and req.message_id == draft.ext_metadata.get("last_message_id"):
            return self._to_response(draft)  # A retry of a turn that was already saved.
        engine = self._policy_loader()
        if engine and draft.ext_metadata.get("policy_version") != engine.version:
            refreshed = self._to_response(draft)
            if citizen_approved(req.text):
                return refreshed  # Consent to an older review card is not new consent.
        if engine and draft.status != DraftStatus.AWAITING_CONFIRM:
            errors = draft.ext_metadata.get("policy_decision",{}).get("field_errors",[])
            definitions = {f["field_id"]:f for f in draft.ext_metadata.get("policy_decision",{}).get("field_definitions",[])}
            if errors:
                field = errors[0]["field_id"]
                definition = definitions.get(field,{})
                text = req.text.strip()
                value,recognized = text,True
                if definition.get("type") == "boolean":
                    normalized = text.lower().strip(".!?।")
                    if normalized in {"yes","true","haan","हाँ","हो","होय"}: value = True
                    elif normalized in {"no","false","nahi","नहीं","नाही"}: value = False
                    else: recognized = False
                elif definition.get("type") == "integer":
                    try: value = int(text)
                    except ValueError: recognized = False
                elif definition.get("type") == "enum":
                    recognized = text in definition.get("constraint","").split("|")
                if recognized:
                    from nivaran_contracts.schemas import PolicyAnswersRequest
                    draft.ext_metadata["last_message_id"] = req.message_id
                    return self.policy_answers(draft,PolicyAnswersRequest(policy_answers={field:value}))
        if draft.status == DraftStatus.AWAITING_CONFIRM and citizen_approved(req.text):
            return self._confirm_from_conversation(draft, req.text)
        draft.ext_metadata["last_message_id"] = req.message_id

        draft.loop_round = min(draft.loop_round + 1, self._settings.max_clarification_rounds)
        draft.language_code = detect_lang(req.text, draft.language_code)
        detected = detect_intake_language(req.text, draft.detected_language)
        if detected != "en" or draft.detected_language == "en":
            draft.detected_language = detected
        if self._is_photo_skip(req.text) and any(
            action.get("type") == "REQUEST_IMAGES"
            for action in (draft.ext_metadata.get("ui_actions") or [])
        ):
            return self.skip_supporting_images(draft)
        if self._intake_agent is not None:
            self._run_agent_turn(draft, req.text)
        else:
            self._apply_text(draft, req.text)
        if (draft.sensitive or draft.identity_hiding) and draft.privacy_mode != PrivacyMode.MASKED_RELAY:
            draft.privacy_mode = PrivacyMode.MASKED_RELAY
            draft.anon_relay_token = draft.anon_relay_token or new_relay_alias()
        if self._intake_agent is None:
            self._recompute_slots(draft, latest_text=req.text)

        self._repo.save_draft(draft)
        self._audit_intake_turn("draft.clarified", draft)
        return self._to_response(draft)

    def _confirm_from_conversation(self, draft: DraftRecord, approval: str) -> DraftSessionResponse:
        """Execute the confirmation tool against the same draft as the web button."""
        receipt = self.confirm(draft)
        lang = approval_language(approval, draft.detected_language or draft.language_code)
        message = f"{FILED.get(lang, FILED['en'])}: {receipt.grievance_id}."
        if receipt.citizen_message:
            message += " " + receipt.citizen_message
        return DraftSessionResponse(
            draft_id=draft.draft_id, status=DraftStatus.SUBMITTED, receipt=receipt,
            detected_language=draft.detected_language, citizen_message=message,
        )

    def resume(self, draft: DraftRecord) -> DraftSessionResponse:
        """Return a saved draft to the citizen who holds its token. Changes nothing."""
        closed = draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST)
        if closed or (draft.expires_at and draft.expires_at <= self._now()):
            raise DraftServiceError("This draft is no longer open", 410)
        response = self._to_response(draft)
        if (draft.ext_metadata.get("google_suggestion_available") and not draft.address
            and draft.latitude is not None and draft.longitude is not None
            and os.environ.get("NIVARAN_GEOCODER") == "google"
            and not (draft.sensitive or draft.identity_hiding or draft.privacy_mode == PrivacyMode.MASKED_RELAY)):
            from domain.google_geocoding import suggest_address

            # Google's text is not stored, so it is looked up again from the pin.
            response.google_address_suggestion = suggest_address(
                draft.latitude, draft.longitude, draft.detected_language or draft.language_code,
            )
        return response

    def edit(self, draft: DraftRecord, req: EditRequest) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot be edited", 409)

        if req.category_id is not None:
            # A supported wire ID is not proof that its policy is active.
            from domain.intake_catalog import load_intake_catalog

            toolbox = getattr(self._intake_agent, "toolbox", None)
            from nivaran_catalog.live_policy import enabled
            catalog = load_intake_catalog() if enabled() else getattr(toolbox, "catalog", None) or load_intake_catalog()
            category_id = str(req.category_id)
            if catalog.get(category_id) is None:
                raise DraftServiceError("Category is not in the current intake catalog", 422)
            draft.category_id = category_id
        if req.confirm_suggested_location or any(value is not None for value in (
            req.broad_location_taluka, req.broad_location_locality, req.address, req.nearby_landmark,
        )):
            from domain.intake_tools import IntakeToolbox, compose_locality, has_verified_gps, is_usable_manual_spot

            taluka = draft.broad_location_taluka
            taluka_id = draft.taluka_id
            if req.broad_location_taluka is not None:
                resolved = IntakeToolbox(self._repo).resolve_taluka(req.broad_location_taluka)
                if resolved["status"] != "MATCHED":
                    raise DraftServiceError("Choose a taluka in Nanded district", 422)
                taluka, taluka_id = resolved["canonical_name"], resolved["taluka_id"]

            address = draft.address if req.address is None else req.address
            landmark = draft.nearby_landmark if req.nearby_landmark is None else req.nearby_landmark
            if req.broad_location_locality is not None:
                address, landmark = req.broad_location_locality, None
            address, landmark = (scrub(value).scrubbed_text.strip() or None for value in (address, landmark))
            address = address if is_usable_manual_spot(address, taluka) else None
            landmark = landmark if is_usable_manual_spot(landmark, taluka) else None
            replacing_pin = has_verified_gps(draft) and taluka_id != draft.taluka_id
            if req.confirm_suggested_location and (
                not draft.ext_metadata.get("google_suggestion_available")
                or not has_verified_gps(draft) or replacing_pin or not taluka_id
                or req.address is not None or req.broad_location_locality is not None
            ):
                raise DraftServiceError("Share your location again or enter the incident address manually", 422)
            if replacing_pin and address and (
                address.startswith("GPS pin (") or address == draft.ext_metadata.get("gps_address")
            ):
                address = None
            if not (address or landmark or (has_verified_gps(draft) and not replacing_pin)):
                raise DraftServiceError("Enter an exact address or a named nearby landmark", 422)
            if replacing_pin:
                draft.latitude = draft.longitude = None
                draft.ext_metadata.pop("accuracy_meters", None)
                draft.ext_metadata.pop("google_suggestion_available", None)
            if address != draft.ext_metadata.get("gps_address"):
                draft.ext_metadata.pop("gps_address", None)

            draft.broad_location_taluka, draft.taluka_id = taluka, taluka_id
            if taluka_id:
                draft.needs_location_triage = False
                if req.broad_location_taluka is not None:
                    draft.ext_metadata.pop("ambiguous_taluka", None)
            draft.address, draft.nearby_landmark = address, landmark
            if address or landmark or req.confirm_suggested_location:
                draft.ext_metadata.pop("gps_needs_address", None)
            draft.broad_location_locality = compose_locality(address, landmark, taluka)
            if address or landmark:
                draft.location_source = "GPS_AND_MANUAL" if has_verified_gps(draft) else "MANUAL"
            self._sync_location_meta(draft)
        if req.urgency is not None:
            draft.urgency = req.urgency
        if req.scrubbed_summary is not None:
            draft.scrubbed_summary = scrub(req.scrubbed_summary).scrubbed_text
            draft.ext_metadata["clean_summary"] = draft.scrubbed_summary

        if req.privacy_requested:
            draft.privacy_mode = PrivacyMode.MASKED_RELAY
            draft.anon_relay_token = draft.anon_relay_token or new_relay_alias()

        if self._intake_agent is None:
            self._recompute_slots(draft)
        elif draft.category_id and draft.intent in {"NEW_GRIEVANCE", "DRAFT_CORRECTION"}:
            self._refresh_intake_stage(draft)
        self._repo.save_draft(draft)
        self._audit("draft.edited", draft_id=draft.draft_id)
        return self._to_response(draft)

    @staticmethod
    def _sync_location_meta(draft: DraftRecord) -> None:
        draft.ext_metadata["address"] = draft.address
        draft.ext_metadata["nearby_landmark"] = draft.nearby_landmark
        draft.ext_metadata["latitude"] = draft.latitude
        draft.ext_metadata["longitude"] = draft.longitude
        draft.ext_metadata["location_source"] = draft.location_source
        draft.ext_metadata["location_prompted"] = draft.location_prompted
        draft.ext_metadata["images_prompted"] = draft.images_prompted
        draft.ext_metadata["images_skipped"] = draft.images_skipped

    @staticmethod
    def _outside_nanded_gps_message(lang: str | None) -> str:
        code = (lang or "en").lower()
        if code.startswith("mr"):
            return (
                "तुमचे सध्याचे GPS स्थान नांदेड जिल्ह्याबाहेरचे दिसते. "
                "निवारण-AI फक्त नांदेड जिल्ह्यातील १६ तालुक्यांतील नागरी तक्रारी हाताळते. "
                "नांदेडबाहेरील तक्रारींसाठी कृपया आपले सरकार पोर्टल (grievances.maharashtra.gov.in), "
                "तुमची स्थानिक महापालिका/नगरपालिका किंवा CPGRAMS (pgportal.gov.in) वापरा. "
                "तुम्ही सध्या नांदेडबाहेर असून नांदेडमधील समस्येची तक्रार नोंदवत असाल, तर कृपया नांदेडमधील तालुका आणि परिसर/खूण खाली टाइप करा."
            )
        if code.startswith("hi"):
            return (
                "आपकी वर्तमान GPS लोकेशन नांदेड़ जिले से बाहर दिखाई देती है। "
                "निवारण-AI केवल नांदेड़ जिले की 16 तहसीलों की नागरिक शिकायतें स्वीकार करता है। "
                "नांदेड़ के बाहर की शिकायतों के लिए कृपया आपले सरकार पोर्टल (grievances.maharashtra.gov.in), "
                "अपने स्थानीय नगर निगम पोर्टल या CPGRAMS (pgportal.gov.in) का उपयोग करें। "
                "यदि आप अभी बाहर हैं लेकिन नांदेड़ के अंदर की समस्या दर्ज करना चाहते हैं, तो कृपया नीचे नांदेड़ की तहसील और इलाका/लैंडमार्क लिखें।"
            )
        return (
            "Your current GPS location appears to be outside Nanded district. "
            "Nivaran-AI only serves civic issues within Nanded district's 16 talukas — for issues outside Nanded, "
            "please report via Maharashtra's Aaple Sarkar portal (grievances.maharashtra.gov.in), your local "
            "municipal portal, or CPGRAMS (pgportal.gov.in). If you are currently travelling and reporting an "
            "issue inside Nanded, just type the Nanded taluka and area/landmark below."
        )

    def _advance_after_photos_step(self, draft: DraftRecord) -> None:
        """Deterministically transition to AWAITING_CONFIRM when all required fields exist."""
        if self._intake_agent is not None:
            self._refresh_intake_stage(draft)
        else:
            self._sync_location_meta(draft)
            self._recompute_slots(draft)

    def apply_location(
        self,
        draft: DraftRecord,
        *,
        latitude: float,
        longitude: float,
        accuracy_meters: float | None = None,
    ) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot accept location", 409)
        from nivaran_catalog.pii_scrubber import scrub_text
        from domain.intake_tools import compose_locality, is_emergency_draft
        from domain.location_geo import inside_nanded, nearest_taluka
        from domain.reverse_geocoding import reverse_geocode

        lat = float(latitude)
        lng = float(longitude)
        lang = draft.detected_language or draft.language_code

        draft.ext_metadata.pop("google_suggestion_available", None)
        if not inside_nanded(lat, lng):
            draft.ext_metadata["gps_outside_nanded"] = True
            draft.ext_metadata["ui_actions"] = []
            draft.status = DraftStatus.NEEDS_INFO
            draft.missing_fields = ["location_spot"]
            draft.pending_questions = [self._outside_nanded_gps_message(lang)]
            self._sync_location_meta(draft)
            self._repo.save_draft(draft)
            self._audit("draft.location.outside_nanded", draft_id=draft.draft_id)
            return self._to_response(draft)

        resolved = nearest_taluka(lat, lng)
        if resolved and draft.taluka_id and draft.taluka_id != resolved[1]:
            raise DraftServiceError(tr("gps_taluka_conflict", lang), 422)

        draft.latitude, draft.longitude = lat, lng
        draft.ext_metadata["accuracy_meters"] = accuracy_meters
        draft.location_prompted = True
        draft.ext_metadata["gps_outside_nanded"] = False
        draft.ext_metadata.pop("ambiguous_taluka", None)
        if draft.address and (
            draft.address.startswith("GPS pin (") or draft.address == draft.ext_metadata.get("gps_address")
        ):
            draft.address = None
        draft.ext_metadata.pop("gps_address", None)
        draft.location_source = "GPS_AND_MANUAL" if draft.address or draft.nearby_landmark else "GPS"
        reverse = None
        google_suggestion = None
        localizable = not is_emergency_draft(draft) and draft.privacy_mode != PrivacyMode.MASKED_RELAY
        if not draft.address and localizable:
            if os.environ.get("NIVARAN_GEOCODER") == "google":
                from domain.google_geocoding import suggest_address

                if accuracy_meters is None or 0 <= accuracy_meters <= 100:
                    google_suggestion = suggest_address(lat, lng, lang)
                    if google_suggestion:
                        draft.ext_metadata["google_suggestion_available"] = True
            else:
                reverse = scrub_text(reverse_geocode(lat, lng, accuracy_meters, lang)).strip() or None
                if reverse:
                    draft.address = reverse
                    draft.ext_metadata["gps_address"] = reverse
        if (localizable and not draft.address and not draft.nearby_landmark and (
            os.environ.get("NIVARAN_REVERSE_GEOCODING") == "1" or os.environ.get("NIVARAN_GEOCODER") == "google"
        )):
            draft.ext_metadata["gps_needs_address"] = True
        else:
            draft.ext_metadata.pop("gps_needs_address", None)
        if resolved and not draft.taluka_id:
            draft.broad_location_taluka, draft.taluka_id = resolved
            draft.needs_location_triage = False
            draft.location_confidence = "HIGH"
        draft.broad_location_locality = compose_locality(draft.address, draft.nearby_landmark, draft.broad_location_taluka)
        self._sync_location_meta(draft)

        note = (
            "Citizen shared the incident location"
            + (f" near {reverse}" if reverse else "")
        )
        if self._intake_agent is not None:
            self._refresh_intake_stage(draft)
        else:
            self._recompute_slots(draft, latest_text=note)
        self._repo.save_draft(draft)
        self._audit("draft.location", draft_id=draft.draft_id, scrubbed_input=draft.scrubbed_summary)
        response = self._to_response(draft)
        if google_suggestion:
            response.google_address_suggestion = google_suggestion
            response.citizen_message = tr("google_gps_suggestion", lang)
            response.questions = [response.citizen_message]
        return response

    def add_attachment(
        self,
        draft: DraftRecord,
        *,
        data: bytes,
        declared_mime: str | None,
    ) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot accept attachments", 409)
        from domain.attachment_store import (
            MAX_BYTES,
            MAX_FILES,
            get_attachment_store,
            sniff_image_mime,
            strip_image_metadata,
        )

        existing = []
        lister = getattr(self._repo, "list_attachments_for_draft", None)
        if callable(lister):
            existing = lister(draft.draft_id)
        if len(existing) >= MAX_FILES:
            raise DraftServiceError("At most 3 photos can be attached", 409)
        if len(data) > MAX_BYTES:
            raise DraftServiceError("Each photo must be 5MB or smaller", 413)
        try:
            mime = sniff_image_mime(data, declared_mime)
            data = strip_image_metadata(data, mime)
        except ValueError as exc:
            raise DraftServiceError(str(exc), 415) from exc
        from domain.photo_relevance import assess_photo, rejection_for_photo
        from os import getenv

        photo_inputs = dict(
            image=data, mime=mime,
            category_label=draft.category_label or (label_for(draft.category_id) if draft.category_id else None),
            scrubbed_summary=draft.scrubbed_summary or draft.scrubbed_text,
            language=draft.detected_language or draft.language_code,
        )
        image_metadata = None
        protected_photo = draft.sensitive or draft.identity_hiding or draft.privacy_mode == PrivacyMode.MASKED_RELAY
        if getenv("NIVARAN_AGENT_WORKFLOW") == "1":
            from agents.judge.evidence import fingerprints
            from security import scrub_text
            from nivaran_contracts.verification import IntakeImageSummary

            try:
                image_hash, pixel_hash = fingerprints(data)
            except (OSError, ValueError) as exc:
                raise DraftServiceError("Upload a readable photo", 415) from exc
            rejection, verdict = (None,None) if protected_photo else assess_photo(**photo_inputs)
            seen = str((verdict or {}).get("seen") or "")
            quality = (verdict or {}).get("quality_ok")
            cues = (verdict or {}).get("landmark_cues")
            summary = IntakeImageSummary(
                image_hash=image_hash, issue_visible=False if verdict and verdict.get("matches") is False else None,
                scene_summary=scrub_text(seen)[:500], quality_ok=quality if isinstance(quality,bool) else None,
                landmark_cues=[scrub_text(str(cue))[:48] for cue in cues[:8] if scrub_text(str(cue)).strip()]
                if isinstance(cues,list) else [],
            )
            image_metadata = (summary.model_dump(),pixel_hash,
                              "ASSESSED" if verdict and summary.quality_ok is True else "INCONCLUSIVE" if verdict else "UNAVAILABLE",
                              verdict.get("model") if verdict else None)
        else:
            rejection = None if protected_photo else rejection_for_photo(**photo_inputs)
        if rejection:
            raise DraftServiceError(rejection, 422)
        # Photos upload in parallel, so check the limit again after the slow photo check.
        if callable(lister) and len(lister(draft.draft_id)) >= MAX_FILES:
            raise DraftServiceError("At most 3 photos can be attached", 409)
        store = get_attachment_store()
        storage_key = store.save(draft.draft_id, data, mime)
        record = AttachmentRecord(
            id=str(uuid.uuid4()),
            draft_id=draft.draft_id,
            grievance_id=None,
            storage_key=storage_key,
            mime_type=mime,
            size_bytes=len(data),
            uploaded_at=self._now(),
        )
        adder = getattr(self._repo, "add_attachment", None)
        if not callable(adder):
            raise DraftServiceError("Attachment storage is unavailable", 500)
        adder(record)
        if image_metadata and hasattr(self._repo,"save_image_summary"):
            self._repo.save_image_summary(record.id,*image_metadata)
        draft.images_prompted = True
        draft.images_skipped = False
        draft.ext_metadata["images_prompted"] = True
        draft.ext_metadata["images_skipped"] = False
        # Do NOT force an LLM round-trip or close REQUEST_IMAGES on the first upload —
        # let citizens attach up to 3 photos, remove any, and click Continue to Review.
        self._repo.save_draft(draft)
        self._audit("draft.attachment", draft_id=draft.draft_id)
        return self._to_response(draft)

    def remove_attachment(self, draft: DraftRecord, attachment_id: str) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot modify attachments", 409)
        deleter = getattr(self._repo, "delete_attachment", None)
        if not callable(deleter):
            raise DraftServiceError("Attachment deletion is unavailable", 500)
        removed = deleter(attachment_id, draft.draft_id)
        if removed is None:
            raise DraftServiceError("Attachment not found", 404)
        from domain.attachment_store import get_attachment_store

        try:
            get_attachment_store().delete(removed.storage_key)
        except Exception:
            pass
        self._repo.save_draft(draft)
        self._audit("draft.attachment.removed", draft_id=draft.draft_id)
        return self._to_response(draft)

    def finish_attachments(self, draft: DraftRecord) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed", 409)
        lister = getattr(self._repo, "list_attachments_for_draft", None)
        has_photos = bool(lister(draft.draft_id)) if callable(lister) else False
        draft.images_prompted = True
        if not has_photos:
            draft.images_skipped = True
        self._advance_after_photos_step(draft)
        self._repo.save_draft(draft)
        self._audit("draft.attachments.done", draft_id=draft.draft_id)
        return self._to_response(draft)

    def skip_supporting_images(self, draft: DraftRecord) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot skip photos", 409)
        draft.images_skipped = True
        draft.images_prompted = True
        self._advance_after_photos_step(draft)
        self._repo.save_draft(draft)
        self._audit("draft.attachments.skipped", draft_id=draft.draft_id)
        return self._to_response(draft)

    def request_location_review(self, draft: DraftRecord) -> DraftSessionResponse:
        from domain.intake_tools import has_concrete_spot

        if (draft.status != DraftStatus.NEEDS_INFO or not draft.taluka_id or not draft.category_id
            or draft.intent != "NEW_GRIEVANCE" or has_concrete_spot(draft)
            or not {"location_spot", "broad_location_locality"}.intersection(draft.missing_fields)):
            raise DraftServiceError("Location review is available for a local grievance missing its exact location", 409)
        draft.needs_location_triage = True
        draft.location_confidence = "LOW"
        draft.ext_metadata["citizen_requested_location_review"] = True
        draft.ext_metadata["ui_actions"] = []
        draft.missing_fields = []
        draft.pending_questions = [tr("location_review", draft.detected_language)]
        draft.status = DraftStatus.AWAITING_CONFIRM
        self._repo.save_draft(draft)
        self._audit("draft.location_review_requested", draft_id=draft.draft_id)
        return self._to_response(draft)

    def confirm(self, draft: DraftRecord, *, recovery_token: str | None = None) -> ConfirmCommitResponse:
        if draft.status == DraftStatus.SUBMITTED and draft.draft_id in self._confirm_cache:
            return self._confirm_cache[draft.draft_id]
        from .policy_intake import apply
        engine = self._policy_loader()
        reviewed_version = draft.ext_metadata.get("policy_version")
        decision = apply(draft,engine)
        if decision and (reviewed_version != engine.version or
                         (not decision.answers_complete and not (draft.sensitive or draft.identity_hiding))):
            self._to_response(draft)
            raise DraftServiceError("Policy changed or needs more information. Refresh the draft and review it again.",409)
        if draft.status != DraftStatus.AWAITING_CONFIRM:
            raise DraftServiceError("Draft is not ready to confirm", 409)
        if not draft.category_id:
            raise DraftServiceError("Cannot confirm a draft without a catalog category", 409)
        sensitive = (
            draft.sensitive
            or draft.identity_hiding
            or draft.privacy_mode == PrivacyMode.MASKED_RELAY
        )
        if self._intake_agent is None and draft.broad_location_locality:
            # Offline keyword path still stores one locality string; copy it into
            # the first-class columns so confirm persistence stays unified.
            draft.address = draft.address or draft.broad_location_locality
            draft.nearby_landmark = draft.nearby_landmark or draft.broad_location_locality
        elif not draft.address and draft.broad_location_locality and draft.nearby_landmark:
            draft.address = draft.broad_location_locality
        from domain.intake_tools import compose_locality, has_concrete_spot, is_emergency_draft

        composed = compose_locality(draft.address, draft.nearby_landmark, draft.broad_location_taluka)
        if composed:
            draft.broad_location_locality = composed
        emergency = sensitive or is_emergency_draft(draft)
        requested_review = (
            draft.ext_metadata.get("citizen_requested_location_review") is True
            and draft.needs_location_triage and bool(draft.taluka_id)
        )
        if not emergency and not requested_review and not has_concrete_spot(draft):
            raise DraftServiceError("Cannot confirm a draft without the exact incident location", 409)
        if not draft.broad_location_taluka and not draft.needs_location_triage and not emergency:
            raise DraftServiceError("Cannot confirm a draft without the exact incident location", 409)

        now = self._now()
        grievance = GrievanceRecord(
            grievance_id="",
            draft_id=draft.draft_id,
            category_id=draft.category_id,
            responsible_department_id=draft.responsible_department_id or "D020",
            category_label=draft.category_label,
            broad_location_taluka=draft.broad_location_taluka,
            broad_location_locality=draft.broad_location_locality,
            address=draft.address,
            nearby_landmark=draft.nearby_landmark,
            latitude=draft.latitude,
            longitude=draft.longitude,
            location_source=draft.location_source or (
                "GPS" if draft.latitude is not None and draft.longitude is not None else "MANUAL"
            ),
            taluka_id=draft.taluka_id,
            priority=draft.urgency,
            privacy_mode=draft.privacy_mode,
            anon_relay_token=draft.anon_relay_token,
            sensitive=draft.sensitive,
            identity_hiding=draft.identity_hiding,
            scrubbed_summary=draft.scrubbed_summary,
            status=GrievanceStatus.SUBMITTED,
            langfuse_trace_url=draft.ext_metadata.get("langfuse_trace_url"),
            submitted_at=now,
            updated_at=now,
            detected_language=draft.detected_language,
            intake_confidence=draft.intake_confidence,
            location_confidence=draft.location_confidence or self._location_confidence(draft),
            needs_location_triage=draft.needs_location_triage,
            is_compound=draft.is_compound,
            secondary_category_ids=list(draft.secondary_category_ids),
            joint_work_order=draft.joint_work_order,
            # Stamp the owner when a logged-in citizen opened the session; stays
            # None (anonymous) otherwise. Reachable by tracking number regardless.
            citizen_id=getattr(draft, "citizen_id", None),
            ext_metadata={
                "submission_channel": draft.channel,
                "policy_answer_defaults": dict(draft.ext_metadata.get("policy_answer_defaults") or {}),
                **({"policy_version":engine.version,"policy_answers":dict(draft.ext_metadata.get("policy_answers") or {})} if engine else {}),
                "department_assignment_pending": True,
                "suggested_department_id": draft.responsible_department_id or "D020",
                "detected_language": draft.detected_language,
                "intake_confidence": draft.intake_confidence,
                "location_confidence": draft.location_confidence,
                "needs_location_triage": draft.needs_location_triage,
                "citizen_requested_location_review": requested_review,
                "is_compound": draft.is_compound,
                "secondary_category_ids": list(draft.secondary_category_ids),
                "joint_work_order": draft.joint_work_order,
                "intent": draft.intent,
                "fallback_reason": draft.fallback_reason or draft.ext_metadata.get("fallback_reason"),
                "embedding_text": draft.ext_metadata.get("embedding_text"),
                "agent_tools": draft.ext_metadata.get("agent_tools"),
                "policy_gate": draft.ext_metadata.get("policy_gate"),
                "misconduct": bool(draft.ext_metadata.get("misconduct")) or alleges_misconduct(draft.scrubbed_text),
                "sentiment": draft.ext_metadata.get("sentiment") or classify_sentiment(draft.scrubbed_text),
                "address": draft.address,
                "nearby_landmark": draft.nearby_landmark,
                "taluka_id": draft.taluka_id,
                "latitude": draft.latitude,
                "longitude": draft.longitude,
                "location_source": draft.location_source,
            },
        )
        raw_receipt = recovery_token or generate_token()
        if engine:
            from dataclasses import asdict
            from nivaran_catalog.live_policy import assess
            result = assess(engine,asdict(grievance))
            grievance.sla_due_at = result.sla_due_at
            grievance.ext_metadata["policy_decision"] = result.model_dump(mode="json")
        from nivaran_catalog.live_policy import PolicyRuntimeChanged
        try:
            event = self._repo.commit_submission(
                draft, grievance, raw_receipt, now + timedelta(days=self._settings.receipt_ttl_days)
            )
        except PolicyRuntimeChanged:
            self._to_response(draft)
            raise DraftServiceError("Policy changed. Refresh and review this same draft again.",409) from None
        if event is None:
            raise DraftServiceError("Draft has already been submitted or changed", 409)
        grievance_id = grievance.grievance_id
        if not self._repo.submission_outbox:
            self._audit("grievance.committed", draft_id=draft.draft_id, grievance_id=grievance_id,
                        scrubbed_input=draft.scrubbed_summary)
            self._publisher.publish(event)

        citizen_message = None
        if draft.needs_location_triage:
            citizen_message = tr("unmapped_takeaway", draft.language_code)
        response = ConfirmCommitResponse(
            grievance_id=grievance_id,
            policy_version=grievance.ext_metadata.get("policy_version"),
            status=GrievanceStatus.SUBMITTED,
            receipt_token=raw_receipt,
            submitted_at=now,
            privacy_mode=draft.privacy_mode,
            detected_language=draft.detected_language,
            intake_confidence=draft.intake_confidence,
            location_confidence=grievance.location_confidence,
            citizen_message=citizen_message,
            needs_location_triage=draft.needs_location_triage,
            is_compound=draft.is_compound,
            fallback_reason=draft.fallback_reason or draft.ext_metadata.get("fallback_reason"),
            langfuse_trace_url=draft.ext_metadata.get("langfuse_trace_url"),
        )
        self._confirm_cache[draft.draft_id] = response
        return response

    def get_status(self, grievance_id: str, *, include_citizen_photos: bool = False) -> GrievanceStatusResponse:
        g = self._repo.get_grievance(grievance_id)
        if g is None:
            raise DraftServiceError("Grievance not found", 404)
        atts = self._repo.list_attachments_for_grievance(g.grievance_id)
        citizen_photos, resolution_photos = [], []
        for attachment in atts:
            proof = attachment.kind == "resolution_proof"
            if not proof and (not include_citizen_photos or attachment.kind not in ("citizen", None)):
                continue
            photo = {
                "id": attachment.id,
                "preview_url": f"/api/attachments/{attachment.id}",
                "mime_type": attachment.mime_type,
                "size_bytes": attachment.size_bytes,
                "caption": attachment.caption,
                "uploaded_at": attachment.uploaded_at,
            }
            (resolution_photos if proof else citizen_photos).append(photo)
        dispute_count = int(getattr(g, "dispute_count", 0) or 0)
        tasks, audit = self._repo.case_activity(g.grievance_id)
        progress = build_progress(g, tasks, audit)
        why = explain(g, department=None, category=None, audit=audit)
        # This lookup is public: a protected case never says what it alleges.
        protected = g.sensitive or g.identity_hiding
        return GrievanceStatusResponse(
            grievance_id=g.grievance_id,
            escalation=getattr(self._repo,"escalation_status",lambda gid:None)(g.grievance_id) if include_citizen_photos else None,
            status=g.status,
            category_id=g.category_id,
            category_label=g.category_label or label_for(g.category_id),
            policy_version=(g.ext_metadata or {}).get("policy_version"),
            field_definitions=(g.ext_metadata or {}).get("policy_decision",{}).get("field_definitions",[]) if include_citizen_photos else [],
            field_errors=(g.ext_metadata or {}).get("policy_decision",{}).get("field_errors",[]) if include_citizen_photos else [],
            policy_answers={k:v for k,v in (g.ext_metadata or {}).get("policy_answers",{}).items() if v is not None} if include_citizen_photos else {},
            responsible_department_id=g.responsible_department_id,
            broad_location_taluka=g.broad_location_taluka,
            priority=g.priority,
            scrubbed_summary=g.scrubbed_summary,
            submitted_at=g.submitted_at,
            resolution_text=getattr(g, "resolution_text", None),
            dispute_count=dispute_count,
            proof_photo_required=dispute_count >= 1 or any(a.kind == "citizen" for a in atts),
            routing_lane=getattr(g, "routing_lane", None),
            solver_path=getattr(g, "solver_path", None),
            incident_code=getattr(g, "incident_code", None),
            citizen_photos=citizen_photos,
            resolution_photos=resolution_photos,
            official_notices=self._repo.notice_citations(grievance_id)
            if include_citizen_photos and os.getenv("NIVARAN_OFFICIAL_NOTICES") == "1"
            and not protected and g.status == GrievanceStatus.RESOLVED_PENDING_ACK else [],
            **progress,
            handled_by=why["handled_by"],
            handling_reason_code="POLICY_LOCK_IDENTITY_HIDING" if protected else why["reason_code"],
            department_reason_code="CATEGORY" if protected else why["department_reason_code"],
        )

    def feedback(
        self,
        grievance_id: str,
        req: FeedbackRequest,
        *,
        is_authenticated: bool,
        citizen_authorized: bool = False,
    ) -> FeedbackResponse:
        g = self._repo.get_grievance(grievance_id)
        if g is None:
            raise DraftServiceError("Grievance not found", 404)

        del is_authenticated
        # Authorization is EITHER a verified receipt_token (anonymous tracking
        # number) OR a citizen JWT whose citizen_id owns the grievance — the
        # latter is checked by the router before this call sets citizen_authorized.
        if not citizen_authorized:
            if not req.receipt_token or not self._repo.verify_receipt(grievance_id, req.receipt_token):
                raise DraftServiceError("Valid receipt_token required for feedback", 403)

        dispute = req.decision == FeedbackDecision.DISPUTE
        if not dispute and g.status == GrievanceStatus.CLOSED:
            return FeedbackResponse(grievance_id=grievance_id, status=g.status)
        if g.status not in _DISPUTE_ALLOWED and not (dispute and g.status == GrievanceStatus.CLOSED):
            raise DraftServiceError("Only resolved cases can receive resolution feedback", 409)
        from domain.incident_desk import enabled as incident_desks_enabled

        if not incident_desks_enabled() and dispute and g.dispute_count and self._repo.has_resolution_proof(grievance_id):
            raise DraftServiceError("The department has supplied photo proof. This case cannot be reopened again.", 409)
        if incident_desks_enabled() and g.status == GrievanceStatus.PARTIALLY_RESOLVED:
            raise DraftServiceError("Work is still in progress", 409)
        status = GrievanceStatus.DISPUTED if dispute else GrievanceStatus.CLOSED
        if not self._repo.apply_feedback(g, status, note=req.note):
            raise DraftServiceError("The case changed. Refresh and try again.", 409)
        return FeedbackResponse(grievance_id=grievance_id, status=status, accepted=True)

    def officer_reopen(self, grievance_id: str):
        g = self._repo.get_grievance(grievance_id)
        if g is None:
            raise DraftServiceError("Grievance not found", 404)
        if g.status != GrievanceStatus.DISPUTED:
            raise DraftServiceError("Only DISPUTED grievances can be reopened", 409)
        g.status = GrievanceStatus.IN_REVIEW
        self._repo.save_grievance(g)
        self._audit("grievance.reopened", grievance_id=grievance_id)
        return g

__all__ = ["DraftService", "DraftServiceError"]
