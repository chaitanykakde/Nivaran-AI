"""Draft lifecycle service: start -> reply -> (edit) -> confirm -> status -> feedback.

Owns the deterministic state machine, token issuance (hash-at-rest), the privacy
rule hierarchy, and the SQS handoff. No LLM is involved in Part 1.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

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
    GrievanceSubmittedEvent,
    GrievanceSubmittedPayload,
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
from .records import AuditRecord, DraftRecord, GrievanceRecord
from .repository import Repository

#: Exact incident place remains required. Taluka is asked at most once, then waived.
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
    ) -> None:
        self._repo = repo
        self._publisher = publisher
        self._settings = settings or default_settings
        self._classifier = classifier
        self._taluka_resolver = taluka_resolver
        self._intake_agent = intake_agent
        self._confirm_cache: dict[str, ConfirmCommitResponse] = {}

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def _audit(self, action: str, *, draft_id=None, grievance_id=None, scrubbed_input=None) -> None:
        payload = AiSystemAuditPayload(
            actor=AI_SYSTEM_ACTOR,
            action=action,
            draft_id=draft_id,
            grievance_id=grievance_id,
            scrubbed_input=scrubbed_input,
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

        if not draft.broad_location_locality:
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
        draft.scrubbed_summary = (draft.scrubbed_text or "")[:500]
        turn = self._intake_agent.run_turn(draft, scrubbed)
        draft.intent = turn.intent
        draft.fallback_reason = turn.fallback_reason or draft.fallback_reason
        draft.pending_questions = [turn.citizen_message] if turn.citizen_message else []
        draft.ext_metadata["agent_tools"] = turn.tool_log
        draft.ext_metadata["agent_reasoning"] = turn.reasoning
        draft.ext_metadata["fallback_reason"] = draft.fallback_reason
        if turn.asked_slot:
            draft.missing_fields = [
                "broad_location_taluka" if turn.asked_slot == "taluka"
                else "broad_location_locality" if turn.asked_slot == "landmark"
                else turn.asked_slot
            ]
        else:
            draft.missing_fields = []
        if turn.ready_for_confirm and draft.category_id:
            draft.status = DraftStatus.AWAITING_CONFIRM
            draft.pending_questions = [turn.citizen_message] if turn.citizen_message else []
        else:
            draft.status = DraftStatus.NEEDS_INFO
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
                    "tools": turn.tool_log,
                    "policy_gate": draft.ext_metadata.get("policy_gate"),
                    "detected_language": draft.detected_language,
                    "intake_confidence": draft.intake_confidence,
                    "location_confidence": draft.location_confidence,
                },
            )
        except Exception:
            draft.ext_metadata["langfuse_trace_url"] = None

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
        return scrubbed

    @staticmethod
    def _to_card(draft: DraftRecord) -> DraftCard:
        return DraftCard(
            category_id=draft.category_id,
            category_label=draft.category_label,
            responsible_department_id=draft.responsible_department_id,
            broad_location_taluka=draft.broad_location_taluka,
            broad_location_locality=draft.broad_location_locality,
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
        return DraftSessionResponse(
            draft_id=draft.draft_id,
            status=draft.status,
            loop_round=draft.loop_round,
            stream_token=stream_token,
            draft_card=self._to_card(draft),
            questions=list(draft.pending_questions),
            missing_required_fields=list(draft.missing_fields),
            expires_at=draft.expires_at,
            detected_language=draft.detected_language,
            intake_confidence=draft.intake_confidence,
            location_confidence=draft.location_confidence,
            privacy_mode=draft.privacy_mode,
            needs_location_triage=draft.needs_location_triage,
            is_compound=draft.is_compound,
            intent=draft.intent,
            citizen_message=(draft.pending_questions[0] if draft.pending_questions else None),
            fallback_reason=draft.fallback_reason or draft.ext_metadata.get("fallback_reason"),
            langfuse_trace_url=draft.ext_metadata.get("langfuse_trace_url"),
        )

    def start_session(self, req: StartSessionRequest) -> DraftSessionResponse:
        idempotency_key = f"{req.channel.value}:{req.message_id}"
        existing = self._repo.get_draft_by_idempotency(idempotency_key)
        if existing is not None:
            return self._to_response(existing, stream_token=None)

        now = self._now()
        raw_token = generate_token()
        language = detect_intake_language(req.text, req.language_code)
        draft = DraftRecord(
            draft_id=str(uuid.uuid4()),
            channel=req.channel.value,
            idempotency_key=idempotency_key,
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
            is_authenticated=req.is_authenticated,
        )
        draft.privacy_mode = privacy_mode
        draft.anon_relay_token = alias
        if self._intake_agent is None:
            self._recompute_slots(draft, latest_text=req.text)

        self._repo.create_draft(draft)
        self._audit("draft.started", draft_id=draft.draft_id, scrubbed_input=draft.scrubbed_summary)
        return self._to_response(draft, stream_token=raw_token)

    def reply(self, draft: DraftRecord, req: ReplyRequest) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot accept replies", 409)

        draft.loop_round = min(draft.loop_round + 1, self._settings.max_clarification_rounds)
        draft.language_code = detect_lang(req.text, draft.language_code)
        detected = detect_intake_language(req.text, draft.detected_language)
        if detected != "en" or draft.detected_language == "en":
            draft.detected_language = detected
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
        self._audit("draft.clarified", draft_id=draft.draft_id, scrubbed_input=draft.scrubbed_summary)
        return self._to_response(draft)

    def edit(self, draft: DraftRecord, req: EditRequest) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED, DraftStatus.EXPIRED_TEST):
            raise DraftServiceError("Draft is closed and cannot be edited", 409)

        if req.category_id is not None:
            draft.category_id = req.category_id.value
        if req.broad_location_locality is not None:
            draft.broad_location_locality = req.broad_location_locality
        if req.urgency is not None:
            draft.urgency = req.urgency
        if req.scrubbed_summary is not None:
            draft.scrubbed_summary = scrub(req.scrubbed_summary).scrubbed_text

        self._recompute_slots(draft)
        self._repo.save_draft(draft)
        self._audit("draft.edited", draft_id=draft.draft_id)
        return self._to_response(draft)

    def confirm(self, draft: DraftRecord) -> ConfirmCommitResponse:
        if draft.status == DraftStatus.SUBMITTED and draft.draft_id in self._confirm_cache:
            return self._confirm_cache[draft.draft_id]
        if draft.status != DraftStatus.AWAITING_CONFIRM:
            raise DraftServiceError("Draft is not ready to confirm", 409)
        if not draft.category_id:
            raise DraftServiceError("Cannot confirm a draft without a catalog category", 409)
        sensitive = (
            draft.sensitive
            or draft.identity_hiding
            or draft.privacy_mode == PrivacyMode.MASKED_RELAY
        )
        if not draft.broad_location_locality and not sensitive:
            raise DraftServiceError("Cannot confirm a draft without the exact incident location", 409)
        if not draft.broad_location_taluka and not draft.needs_location_triage and not sensitive:
            raise DraftServiceError("Cannot confirm a draft without the exact incident location", 409)

        now = self._now()
        grievance_id = self._repo.next_grievance_id(now.year)
        grievance = GrievanceRecord(
            grievance_id=grievance_id,
            draft_id=draft.draft_id,
            category_id=draft.category_id,
            responsible_department_id=draft.responsible_department_id or "D020",
            category_label=draft.category_label,
            broad_location_taluka=draft.broad_location_taluka,
            broad_location_locality=draft.broad_location_locality,
            priority=draft.urgency,
            privacy_mode=draft.privacy_mode,
            anon_relay_token=draft.anon_relay_token,
            sensitive=draft.sensitive,
            identity_hiding=draft.identity_hiding,
            scrubbed_summary=draft.scrubbed_summary,
            status=GrievanceStatus.SUBMITTED,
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
                "detected_language": draft.detected_language,
                "intake_confidence": draft.intake_confidence,
                "location_confidence": draft.location_confidence,
                "needs_location_triage": draft.needs_location_triage,
                "is_compound": draft.is_compound,
                "secondary_category_ids": list(draft.secondary_category_ids),
                "joint_work_order": draft.joint_work_order,
                "intent": draft.intent,
                "fallback_reason": draft.fallback_reason or draft.ext_metadata.get("fallback_reason"),
                "embedding_text": draft.ext_metadata.get("embedding_text"),
                "agent_tools": draft.ext_metadata.get("agent_tools"),
                "policy_gate": draft.ext_metadata.get("policy_gate"),
            },
        )
        self._repo.create_grievance(grievance)

        raw_receipt = generate_token()
        self._repo.add_receipt(
            grievance_id,
            raw_receipt,
            expires_at=now + timedelta(days=self._settings.receipt_ttl_days),
        )

        draft.status = DraftStatus.SUBMITTED
        draft.stream_token_hash = None
        self._repo.save_draft(draft)

        self._audit("grievance.committed", draft_id=draft.draft_id, grievance_id=grievance_id,
                    scrubbed_input=draft.scrubbed_summary)
        event = GrievanceSubmittedEvent(
            payload=GrievanceSubmittedPayload(
                grievance_id=grievance_id,
                draft_id=draft.draft_id,
                category_id=grievance.category_id,
                department_id=grievance.responsible_department_id,
                broad_location_taluka=grievance.broad_location_taluka,
                priority=grievance.priority,
                sensitive=grievance.sensitive,
                identity_hiding=grievance.identity_hiding,
            )
        )
        self._publisher.publish(event)

        citizen_message = None
        if draft.needs_location_triage:
            citizen_message = tr("unmapped_takeaway", draft.language_code)
        response = ConfirmCommitResponse(
            grievance_id=grievance_id,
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

    def get_status(self, grievance_id: str) -> GrievanceStatusResponse:
        g = self._repo.get_grievance(grievance_id)
        if g is None:
            raise DraftServiceError("Grievance not found", 404)
        return GrievanceStatusResponse(
            grievance_id=g.grievance_id,
            status=g.status,
            category_id=g.category_id,
            category_label=g.category_label or label_for(g.category_id),
            responsible_department_id=g.responsible_department_id,
            broad_location_taluka=g.broad_location_taluka,
            priority=g.priority,
            scrubbed_summary=g.scrubbed_summary,
            submitted_at=g.submitted_at,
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

        if req.decision == FeedbackDecision.DISPUTE:
            if g.status not in _DISPUTE_ALLOWED:
                raise DraftServiceError(
                    "Only resolved or partially resolved grievances can be disputed",
                    409,
                )
            g.status = GrievanceStatus.DISPUTED
            self._route_dispute(grievance_id)
        else:
            if g.status in (GrievanceStatus.RESOLVED, GrievanceStatus.CLOSED):
                g.status = GrievanceStatus.CLOSED
            else:
                g.status = g.status
        self._repo.save_grievance(g)
        self._audit(f"grievance.feedback.{req.decision.value.lower()}", grievance_id=grievance_id)
        return FeedbackResponse(grievance_id=grievance_id, status=g.status, accepted=True)

    def officer_reopen(self, grievance_id: str):
        g = self._repo.get_grievance(grievance_id)
        if g is None:
            raise DraftServiceError("Grievance not found", 404)
        if g.status != GrievanceStatus.DISPUTED:
            raise DraftServiceError("Only DISPUTED grievances can be reopened", 409)
        g.status = GrievanceStatus.IN_REVIEW
        self._repo.save_grievance(g)
        self._route_dispute(grievance_id)
        self._audit("grievance.reopened", grievance_id=grievance_id)
        return g

    def _route_dispute(self, grievance_id: str) -> None:
        import json
        import os

        dsn = os.environ.get("DATABASE_URL")
        if not dsn or os.environ.get("NIVARAN_DB_PERSIST") != "1":
            return
        import psycopg

        kwargs = {"autocommit": True, "connect_timeout": 5}
        if os.environ.get("PGBOUNCER", "0") == "1":
            kwargs["prepare_threshold"] = None
        with psycopg.connect(dsn.replace("postgresql+psycopg://", "postgresql://"), **kwargs) as conn:
            conn.execute(
                """
                UPDATE grievances
                SET routing_lane = 'HUMAN_QUEUE',
                    routing_reason_code = 'DISPUTE_REOPEN',
                    dispute_count = dispute_count + 1,
                    updated_at = NOW()
                WHERE grievance_id = %s
                """,
                (grievance_id,),
            )
            conn.execute(
                """
                INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
                VALUES (%s, 'ROUTE_READY', 'GRIEVANCE', %s, %s::jsonb)
                ON CONFLICT (idempotency_key) DO NOTHING
                """,
                (
                    f"route:{grievance_id}:dispute:{int(__import__('time').time())}",
                    grievance_id,
                    json.dumps({"grievance_id": grievance_id, "reason_code": "DISPUTE_REOPEN"}),
                ),
            )
            conn.execute(
                """
                INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
                VALUES ('AI_SYSTEM', 'AI_SYSTEM', 'comp3-router', 'comp3.dispute_requeue', %s, 'DISPUTE_REOPEN', '{}'::jsonb)
                """,
                (grievance_id,),
            )


__all__ = ["DraftService", "DraftServiceError"]
