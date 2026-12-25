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
from nivaran_contracts.i18n import detect_lang, normalize_lang, tr
from nivaran_contracts.validation import validate_complaint_text

from config import Settings, settings as default_settings
from security import new_relay_alias, scrub
from .category_labels import label_for
from .classify import LOW_CONFIDENCE_CATEGORIES, classify, extract_locality, extract_taluka
from .publisher import Publisher
from .records import AuditRecord, DraftRecord, GrievanceRecord
from .repository import Repository

#: Mandatory slots that gate AWAITING_CONFIRM. Locality stays optional in Part 1.
_REQUIRED_SLOTS = ("broad_location_taluka",)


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
    ) -> None:
        self._repo = repo
        self._publisher = publisher
        self._settings = settings or default_settings
        # Optional LLM intake-agent classifier (text -> CategoryPolicy). When None,
        # the deterministic keyword classifier is used (offline default).
        self._classifier = classifier
        # Optional catalog-backed taluka resolver (text -> taluka|None). Unifies
        # the API with the agent on one closed taluka list; falls back to keywords.
        self._taluka_resolver = taluka_resolver
        # Ephemeral idempotency cache for /confirm (raw receipt never hits the DB).
        self._confirm_cache: dict[str, ConfirmCommitResponse] = {}

    # --- helpers ---------------------------------------------------------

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
        """Privacy rule hierarchy: sensitive/identity_hiding ALWAYS wins and forces
        MASKED_RELAY + ANON alias, overriding login state."""
        if sensitive or identity_hiding or privacy_requested:
            return PrivacyMode.MASKED_RELAY, new_relay_alias()
        if is_authenticated:
            return PrivacyMode.IDENTIFIED, None
        return PrivacyMode.ANONYMOUS, None

    def _recompute_slots(self, draft: DraftRecord) -> None:
        """Set missing_fields + grouped questions, and advance status."""
        # No usable description yet (input was junk/insufficient): ask for one in-chat
        # and block confirm. No LLM was called for this draft.
        lang = draft.language_code
        if not draft.category_id:
            draft.missing_fields = ["description"]
            draft.pending_questions = [tr("describe", lang)]
            draft.status = DraftStatus.NEEDS_INFO
            return
        missing = [s for s in _REQUIRED_SLOTS if not getattr(draft, s)]
        draft.missing_fields = missing

        # Taluka is asked AT MOST ONCE per session (interactive, non-repetitive).
        # If it is still missing after that single ask, we DO NOT re-ask — we advance
        # the draft with whatever location we have. A taluka named in any turn (the
        # complaint OR a one-word reply like "Nanded"/"मुखेड") is auto-filled by
        # _apply_text, so a genuine answer resolves it immediately without re-prompting.
        taluka_missing = "broad_location_taluka" in missing
        ask_taluka = taluka_missing and not draft.taluka_prompted

        questions: list[str] = []
        if ask_taluka:
            questions.append(tr("taluka", lang))
            # A second grouped question keeps turns to 2-3 questions, never 1-by-1.
            questions.append(tr("when", lang))
            draft.taluka_prompted = True
        draft.pending_questions = questions

        cap_reached = draft.loop_round >= self._settings.max_clarification_rounds
        # Advance to confirm when there's nothing left to ask this turn: either the
        # required slots are filled, the single taluka ask is spent, or the cap hit.
        if not questions or cap_reached:
            draft.status = DraftStatus.AWAITING_CONFIRM
            draft.pending_questions = []
        else:
            draft.status = DraftStatus.NEEDS_INFO

    def _apply_text(self, draft: DraftRecord, raw_text: str) -> str:
        """Scrub text, merge into the draft, (re)classify, extract taluka."""
        result = scrub(raw_text)
        scrubbed = result.scrubbed_text
        draft.scrubbed_text = (
            f"{draft.scrubbed_text}\n{scrubbed}" if draft.scrubbed_text else scrubbed
        )
        draft.scrubbed_summary = (draft.scrubbed_text or "")[:500]

        # Completeness gate: if the accumulated text is still junk/greetings, do NOT
        # call the classifier/LLM (saves credits) — we ask for a description instead.
        ok, _ = validate_complaint_text(draft.scrubbed_text)
        if not ok:
            draft.category_id = None
            return scrubbed

        # Intake-agent (LLM) classifier when configured, else deterministic keywords.
        policy = self._classifier(draft.scrubbed_text) if self._classifier else classify(draft.scrubbed_text)
        if policy is not None:
            from nivaran_catalog.category_canonicalize import canonical_category_id

            canon = canonical_category_id(draft.scrubbed_text, policy.category_id)
            if canon and canon != policy.category_id:
                from domain.classify import policy_for

                policy = policy_for(canon) or classify(draft.scrubbed_text) or policy
        if policy is None or policy.category_id in LOW_CONFIDENCE_CATEGORIES:
            # No civic category, or only the generic coordination bucket (what the
            # LLM falls back to for junk/vague text): never file a mislabeled grievance.
            # Leave category unset so _recompute_slots asks for a proper description.
            draft.category_id = None
            return scrubbed
        draft.category_id = policy.category_id
        draft.category_label = policy.category_label
        draft.responsible_department_id = policy.department_id
        draft.sensitive = draft.sensitive or policy.sensitive
        draft.identity_hiding = draft.identity_hiding or policy.identity_hiding
        if draft.urgency == Urgency.MEDIUM:
            draft.urgency = policy.default_priority

        taluka = (
            self._taluka_resolver(draft.scrubbed_text)
            if self._taluka_resolver
            else extract_taluka(draft.scrubbed_text)
        )
        # The catalog resolver is taluka-only; always keep the deterministic scan
        # as a fallback so a taluka already in the text is never missed/re-asked.
        if not taluka:
            taluka = extract_taluka(draft.scrubbed_text)
        if taluka:
            draft.broad_location_taluka = taluka

        # OPTIONAL locality/landmark (never gates confirm) — only ever adds signal.
        if not draft.broad_location_locality:
            locality = extract_locality(draft.scrubbed_text)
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
        )

    # --- lifecycle -------------------------------------------------------

    def start_session(self, req: StartSessionRequest) -> DraftSessionResponse:
        idempotency_key = f"{req.channel.value}:{req.message_id}"

        # Idempotent dedup by (channel, message_id): return existing draft, no new token.
        existing = self._repo.get_draft_by_idempotency(idempotency_key)
        if existing is not None:
            return self._to_response(existing, stream_token=None)

        now = self._now()
        raw_token = generate_token()
        draft = DraftRecord(
            draft_id=str(uuid.uuid4()),
            channel=req.channel.value,
            idempotency_key=idempotency_key,
            status=DraftStatus.DRAFT,
            stream_token_hash=hash_token(raw_token),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(hours=self._settings.draft_ttl_hours),
            # Detect from the text too, so a Devanagari complaint gets hi/mr
            # clarifications even when the client forgot to set language_code.
            language_code=detect_lang(req.text, req.language_code),
        )

        self._apply_text(draft, req.text)
        privacy_mode, alias = self._resolve_privacy(
            sensitive=draft.sensitive,
            identity_hiding=draft.identity_hiding,
            privacy_requested=req.privacy_requested,
            is_authenticated=req.is_authenticated,
        )
        draft.privacy_mode = privacy_mode
        draft.anon_relay_token = alias
        self._recompute_slots(draft)

        self._repo.create_draft(draft)
        self._audit("draft.started", draft_id=draft.draft_id, scrubbed_input=draft.scrubbed_summary)
        return self._to_response(draft, stream_token=raw_token)

    def reply(self, draft: DraftRecord, req: ReplyRequest) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED):
            raise DraftServiceError("Draft is closed and cannot accept replies", 409)

        draft.loop_round = min(draft.loop_round + 1, self._settings.max_clarification_rounds)
        # Re-detect language on replies: if the citizen switches to (or first uses)
        # Marathi/Hindi, later clarifications follow. An explicit prior hi/mr choice
        # is preserved — a Latin reply never downgrades it back to English.
        draft.language_code = detect_lang(req.text, draft.language_code)
        self._apply_text(draft, req.text)
        # Re-evaluate privacy in case a reply pushed it into a sensitive category.
        if (draft.sensitive or draft.identity_hiding) and draft.privacy_mode != PrivacyMode.MASKED_RELAY:
            draft.privacy_mode = PrivacyMode.MASKED_RELAY
            draft.anon_relay_token = draft.anon_relay_token or new_relay_alias()
        self._recompute_slots(draft)

        self._repo.save_draft(draft)
        self._audit("draft.clarified", draft_id=draft.draft_id, scrubbed_input=draft.scrubbed_summary)
        return self._to_response(draft)

    def edit(self, draft: DraftRecord, req: EditRequest) -> DraftSessionResponse:
        if draft.status in (DraftStatus.SUBMITTED, DraftStatus.EXPIRED):
            raise DraftServiceError("Draft is closed and cannot be edited", 409)

        if req.category_id is not None:
            draft.category_id = req.category_id.value
        if req.broad_location_locality is not None:
            draft.broad_location_locality = req.broad_location_locality
        if req.urgency is not None:
            draft.urgency = req.urgency
        if req.scrubbed_summary is not None:
            # Citizen-provided edits are scrubbed too (never trust raw text).
            draft.scrubbed_summary = scrub(req.scrubbed_summary).scrubbed_text

        self._recompute_slots(draft)
        self._repo.save_draft(draft)
        self._audit("draft.edited", draft_id=draft.draft_id)
        return self._to_response(draft)

    def confirm(self, draft: DraftRecord) -> ConfirmCommitResponse:
        # Idempotent re-confirm: return the cached commit (raw receipt kept only
        # in-process; it is never persisted — the DB holds the hash alone).
        if draft.status == DraftStatus.SUBMITTED and draft.draft_id in self._confirm_cache:
            return self._confirm_cache[draft.draft_id]
        if draft.status != DraftStatus.AWAITING_CONFIRM:
            raise DraftServiceError("Draft is not ready to confirm", 409)
        if not draft.category_id:
            raise DraftServiceError("Cannot confirm a draft without a catalog category", 409)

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
        )
        self._repo.create_grievance(grievance)

        raw_receipt = generate_token()
        self._repo.add_receipt(
            grievance_id,
            raw_receipt,
            expires_at=now + timedelta(days=self._settings.receipt_ttl_days),
        )

        # Mark draft submitted and revoke the stream token.
        draft.status = DraftStatus.SUBMITTED
        draft.stream_token_hash = None
        self._repo.save_draft(draft)

        # Audit the commit BEFORE publishing, then hand off to Part 2 via SQS.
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

        response = ConfirmCommitResponse(
            grievance_id=grievance_id,
            status=GrievanceStatus.SUBMITTED,
            receipt_token=raw_receipt,
            langfuse_trace_url=None,
            submitted_at=now,
        )
        self._confirm_cache[draft.draft_id] = response
        return response

    # --- read-only + feedback -------------------------------------------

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
        self, grievance_id: str, req: FeedbackRequest, *, is_authenticated: bool
    ) -> FeedbackResponse:
        g = self._repo.get_grievance(grievance_id)
        if g is None:
            raise DraftServiceError("Grievance not found", 404)

        # Fail closed: Confirm/Dispute always requires the hashed receipt token.
        # The former is_authenticated query-string bypass is removed.
        del is_authenticated
        if not req.receipt_token or not self._repo.verify_receipt(grievance_id, req.receipt_token):
            raise DraftServiceError("Valid receipt_token required for feedback", 403)

        if req.decision == FeedbackDecision.DISPUTE:
            g.status = GrievanceStatus.DISPUTED
            self._route_dispute(grievance_id)
        else:
            # Citizen CONFIRM accepts the resolution; it does not reopen review.
            if g.status in (GrievanceStatus.RESOLVED, GrievanceStatus.CLOSED):
                g.status = GrievanceStatus.CLOSED
            else:
                g.status = g.status
        self._repo.save_grievance(g)
        self._audit(f"grievance.feedback.{req.decision.value.lower()}", grievance_id=grievance_id)
        return FeedbackResponse(grievance_id=grievance_id, status=g.status, accepted=True)

    def officer_reopen(self, grievance_id: str):
        """Officer action: move a grievance (e.g. DISPUTED) back to human review."""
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
        """DISPUTE always returns to the owning department HUMAN_QUEUE."""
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
