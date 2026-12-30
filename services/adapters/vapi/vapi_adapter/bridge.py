"""One process, bounded ephemeral state, per-call serialization and fail-closed writes."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError

from nivaran_catalog.pii_scrubber import scrub_text
from nivaran_contracts import ConfirmCommitResponse, DraftSessionResponse, EditRequest

from .backend import BackendError, IntakeBackend
from .config import Settings


class ToolError(Exception):
    pass


class EmptyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class StartArgs(EmptyArgs):
    text: str = Field(min_length=3, max_length=6000)
    language_code: str | None = Field(default=None, max_length=16)
    privacy_requested: StrictBool = False


class ReplyArgs(EmptyArgs):
    text: str = Field(min_length=1, max_length=6000)


TOOLS = {
    "nivaran_start": StartArgs, "nivaran_reply": ReplyArgs,
    "nivaran_edit": EditRequest, "nivaran_review": EmptyArgs, "nivaran_confirm": EmptyArgs,
}


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    # Preserve Devanagari vowel signs/marks; \w alone does not preserve them.
    return " ".join("".join(ch if ch.isspace() or unicodedata.category(ch)[0] in "LMN"
                            else " " for ch in text).split())


# Keep explicit confirmation phrases for review prompts; matcher also accepts
# natural affirmative Hindi/Hinglish/Marathi/English utterances while strictly
# rejecting questions, negations, hesitations, and correction requests.
CONFIRMATION_PHRASES = (
    "yes", "yes please", "yes submit", "Yes submit my grievance", "Yes file my complaint",
    "haan", "han", "ha", "हाँ", "हां", "जी हाँ", "जी हां",
    "हाँ मेरी शिकायत दर्ज करें", "हां मेरी शिकायत दर्ज करें",
    "ho", "hoy", "हो", "होय", "हो माझी तक्रार नोंदवा",
)
CONFIRMATIONS = frozenset(normalize(text) for text in CONFIRMATION_PHRASES)

_NEGATION_OR_HOLD_TOKENS = frozenset(normalize(w) for w in (
    "no", "not", "dont", "don't", "nope", "never", "cancel", "stop", "wait", "hold",
    "later", "maybe", "wrong", "incorrect", "change", "edit", "update", "fix", "actually",
    "nahi", "nahin", "nai", "na", "mat", "ruk", "ruko", "baad", "galat", "badal", "badlo",
    "नहीं", "नही", "ना", "मत", "रुको", "रुक", "गलत", "बदल", "बदलो", "कैंसल",
    "nako", "thamba", "chuk", "badla", "नाही", "नको", "थांबा", "चूक", "बदला",
))
_STRONG_AFFIRMATIVE_TOKENS = frozenset(normalize(w) for w in (
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed", "submit", "proceed",
    "haan", "han", "ha", "haa", "हाँ", "हां", "हा", "दर्ज", "सबमिट", "कन्फर्म",
    "ho", "hoy", "हो", "होय", "नोंदवा",
))


def is_confirmation(text: str) -> bool:
    if "?" in text or "？" in text:
        return False
    norm = normalize(text)
    if not norm:
        return False
    if norm in CONFIRMATIONS:
        return True
    tokens = norm.split()
    if len(tokens) > 16:
        return False
    token_set = set(tokens)
    if token_set & _NEGATION_OR_HOLD_TOKENS:
        return False
    return bool(token_set & _STRONG_AFFIRMATIVE_TOKENS)


@dataclass(repr=False)
class Session:
    created: float
    expires: float
    touched: float
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    phase: str = "NEW"
    draft_id: str | None = None
    stream_token: str | None = None
    receipt_token: str | None = None
    draft: dict = field(default_factory=dict)
    committed: dict | None = None
    cache: dict = field(default_factory=dict)
    review_at: float | None = None
    consent_at: float | None = None
    transcript_at: float = 0

    def disarm(self):
        self.review_at = self.consent_at = None

    def clear(self, phase):
        self.phase = phase
        self.draft_id = self.stream_token = self.receipt_token = None
        self.draft.clear()
        self.cache.clear()
        self.committed = None
        self.disarm()


def _filter_model_fields(raw, model_cls):
    if not isinstance(raw, dict):
        return raw
    return {key: value for key, value in raw.items() if key in model_cls.model_fields}


def _project_backend_draft(raw):
    if not isinstance(raw, dict):
        return raw
    filtered = _filter_model_fields(raw, DraftSessionResponse)
    filtered.pop("receipt", None)
    filtered.pop("google_address_suggestion", None)
    card = filtered.get("draft_card")
    card_model = DraftSessionResponse.model_fields["draft_card"].annotation
    if isinstance(card, dict) and hasattr(card_model, "model_fields"):
        filtered["draft_card"] = _filter_model_fields(card, card_model)
    return filtered


def _project_backend_confirm(raw):
    return _filter_model_fields(raw, ConfirmCommitResponse)


class Bridge:
    def __init__(self, settings: Settings, backend: IntakeBackend, clock=time.time):
        self.settings, self.backend, self.clock = settings, backend, clock
        self.booted_at = clock()
        self.sessions: dict[str, Session] = {}
        # Keyed fingerprints cannot be used as a dictionary of short caller utterances.
        self.fingerprint_key = settings.webhook_secret.get_secret_value().encode()

    def sweep(self):
        now = self.clock()
        for key, session in list(self.sessions.items()):
            if session.lock.locked():
                continue
            if now >= session.expires:
                session.clear("EXPIRED")
                del self.sessions[key]
            elif now - session.touched >= self.settings.idle_ttl_seconds:
                # Keep a content-free tombstone until absolute expiry: never resurrect a draft.
                session.clear("EXPIRED")

    def session(self, call):
        self.sweep()
        try:
            call_id = str(UUID(call["id"]))
            created = datetime.fromisoformat(call["createdAt"].replace("Z", "+00:00"))
            if created.tzinfo is None:
                raise ValueError
            created = created.timestamp()
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ToolError("invalid_call_context") from None
        now = self.clock()
        if (call.get("assistantId") != self.settings.assistant_id
                or call.get("orgId") != self.settings.org_id
                or call.get("type") not in {"inboundPhoneCall", "webCall"}):
            raise ToolError("call_not_allowed")
        if created < self.booted_at or created > now + 5 or now >= created + self.settings.session_ttl_seconds:
            raise ToolError("call_expired_or_predates_process")
        session = self.sessions.get(call_id)
        if session and session.created != created:
            raise ToolError("call_context_changed")
        if session is None:
            if len(self.sessions) >= self.settings.max_sessions:
                raise ToolError("adapter_at_capacity")
            session = self.sessions[call_id] = Session(
                created, created + self.settings.session_ttl_seconds, now)
        return call_id, session

    async def handle(self, message):
        call_id, session = self.session(message.get("call", {}))
        async with session.lock:
            now = self.clock()
            if now >= session.expires or now - session.touched >= self.settings.idle_ttl_seconds:
                session.clear("EXPIRED")
            session.touched = now
            kind = message.get("type")
            if kind == "end-of-call-report" or (kind == "status-update" and message.get("status") == "ended"):
                session.clear("ENDED")
                return {}
            if session.phase in {"ENDED", "EXPIRED"}:
                raise ToolError("call_closed")
            if kind in {"transcript", 'transcript[transcriptType="final"]'}:
                self.transcript(session, message)
                return {}
            if kind == "status-update":
                return {}
            if kind != "tool-calls":
                raise ToolError("unsupported_event")
            calls = message.get("toolCallList")
            if not isinstance(calls, list) or not 1 <= len(calls) <= 8:
                raise ToolError("invalid_tool_call_list")
            ids = [c.get("id") for c in calls if isinstance(c, dict)]
            if (len(ids) != len(calls) or any(not isinstance(i, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,128}", i) for i in ids) or len(set(ids)) != len(ids)):
                raise ToolError("invalid_tool_call_ids")
            # One operation per turn; separate mutating calls must not race or pre-consent a review.
            if len(calls) > 1:
                return {"results": [{"toolCallId": i, "error": "one_tool_per_turn_required"} for i in ids]}
            return {"results": [await self.tool(call_id, session, calls[0])]}

    def transcript(self, session, message):
        if message.get("role") != "user":
            return
        timestamp = message.get("timestamp")
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
            session.consent_at = None
            return
        at, now = timestamp / 1000, self.clock()
        if not session.created <= at <= now + 5 or at < session.transcript_at:
            return
        session.transcript_at = at
        session.consent_at = None
        final = message.get("transcriptType") == "final" or message.get("type") == 'transcript[transcriptType="final"]'
        text = message.get("transcript")
        if (final and isinstance(text, str) and len(text) <= 200 and not message.get("isFiltered")
                and session.review_at is not None and session.review_at < at <= now
                and now - session.review_at <= self.settings.confirmation_ttl_seconds
                and is_confirmation(text)):
            session.consent_at = at

    async def tool(self, call_id, session, tool):
        tool_id = tool["id"]
        function = tool.get("function", {})
        if tool.get("type") != "function" or not isinstance(function, dict):
            return {"toolCallId": tool_id, "error": "invalid_function"}
        name, args = function.get("name"), function.get("arguments", {})
        try:
            # Current Vapi sends an object; accept JSON strings from compatible providers too.
            if isinstance(args, str):
                args = json.loads(args)
            if not isinstance(name, str) or name not in TOOLS or not isinstance(args, dict):
                raise ValueError
            validated = TOOLS[name].model_validate_json(json.dumps(args), strict=True)
            canonical = json.dumps([name, validated.model_dump(mode="json")], sort_keys=True)
        except (ValueError, TypeError, ValidationError):
            return {"toolCallId": tool_id, "error": "invalid_tool_arguments"}
        fingerprint = hmac.new(self.fingerprint_key, canonical.encode(), hashlib.sha256).digest()
        previous = session.cache.get(tool_id)
        if previous:
            if previous[0] != fingerprint:
                return {"toolCallId": tool_id, "error": "tool_call_id_reused_with_different_arguments"}
            return previous[1]
        if len(session.cache) >= self.settings.max_tools_per_call:
            return {"toolCallId": tool_id, "error": "call_operation_limit"}
        try:
            value = await self.execute(call_id, session, tool_id, name, validated)
            result = {"toolCallId": tool_id, "result": json.dumps(value, ensure_ascii=False, separators=(",", ":"))}
        except ToolError as error:
            result = {"toolCallId": tool_id, "error": str(error)}
        except BackendError as error:
            session.disarm()
            if error.ambiguous:
                session.phase = "UNCERTAIN"
            result = {"toolCallId": tool_id, "error": error.code}
        except Exception:
            # Unknown failures may follow a successful write. Never log exceptions/payloads.
            session.phase = "UNCERTAIN"
            session.disarm()
            result = {"toolCallId": tool_id, "error": "operation_outcome_unknown"}
        session.cache[tool_id] = (fingerprint, result)
        return result

    @staticmethod
    def public_draft(data):
        card = data["draft_card"]
        return {
            "status": data["status"], "questions": data["questions"],
            "missing_required_fields": data["missing_required_fields"],
            "citizen_message": data["citizen_message"],
            "draft_card": {key: card[key] for key in (
                "category_id", "category_label", "broad_location_taluka", "broad_location_locality",
                "address", "nearby_landmark", "urgency", "privacy_mode", "scrubbed_summary")},
        }

    async def execute(self, call_id, session, tool_id, name, args):
        if session.phase == "UNCERTAIN":
            raise ToolError("outcome_unknown_do_not_resubmit_use_human_support")
        if session.phase == "SUBMITTED":
            if name == "nivaran_confirm":
                return session.committed
            raise ToolError("call_already_submitted")
        if name == "nivaran_review":
            if session.draft.get("status") != "AWAITING_CONFIRM":
                raise ToolError("draft_not_ready")
            session.review_at = self.clock()
            session.consent_at = None
            return {**self.public_draft(session.draft), "confirmation_required": True,
                    "confirmation_prompt": "If everything looks right, just say Yes (English), Haan / हाँ (Hindi), or Ho / हो (Marathi) to submit.",
                    "accepted_confirmation_phrases": list(CONFIRMATION_PHRASES)}
        if name == "nivaran_confirm":
            now = self.clock()
            if (session.draft.get("status") != "AWAITING_CONFIRM" or session.review_at is None
                    or session.consent_at is None or session.consent_at <= session.review_at
                    or now - session.review_at > self.settings.confirmation_ttl_seconds):
                raise ToolError("fresh_explicit_caller_confirmation_required")
            if not self.settings.submission_enabled:
                raise ToolError("submission_disabled_pending_stub_validation")
            session.disarm()  # consume authorization before the only irreversible operation
            raw = await self.backend.request("confirm", draft_id=session.draft_id, token=session.stream_token)
            try:
                confirmed = ConfirmCommitResponse.model_validate(_project_backend_confirm(raw))
                if confirmed.status.value != "SUBMITTED" or not re.fullmatch(r"GRV-\d{4}-\d{6,}", confirmed.grievance_id):
                    raise ValueError
            except ValueError:
                raise BackendError("invalid_backend_response", ambiguous=True) from None
            session.receipt_token = confirmed.receipt_token
            session.stream_token = None
            session.phase = "SUBMITTED"
            session.committed = {"grievance_id": confirmed.grievance_id, "status": "SUBMITTED",
                                 "submitted_at": confirmed.submitted_at.isoformat(),
                                 "citizen_message": confirmed.citizen_message}
            return session.committed
        session.disarm()  # every correction/reply invalidates review and consent
        if name == "nivaran_start":
            if session.phase != "NEW":
                raise ToolError("draft_already_started_use_reply_or_edit")
            body = {"channel": "VOICE", "message_id": f"vapi:{call_id}", "text": scrub_text(args.text),
                    "transcript_source": "server_stt", "language_code": args.language_code,
                    "privacy_requested": args.privacy_requested}
            operation = "start"
        else:
            if session.phase != "DRAFT":
                raise ToolError("start_draft_first")
            operation = "reply" if name == "nivaran_reply" else "edit"
            if operation == "reply":
                # The shared intake API can file on a natural-language reply at review.
                # Vapi filings must use its dedicated consent-checked confirm operation.
                if session.draft.get("status") == "AWAITING_CONFIRM":
                    raise ToolError("use_edit_or_review_and_confirm")
                body = {"message_id": f"vapi:{tool_id}", "text": scrub_text(args.text)}
            else:
                body = args.model_dump(mode="json", exclude_unset=True)
                if any(isinstance(v, str) and len(v) > 6000 for v in body.values()):
                    raise ToolError("invalid_tool_arguments")
                for key in ("scrubbed_summary", "address", "nearby_landmark", "broad_location_locality"):
                    if isinstance(body.get(key), str):
                        body[key] = scrub_text(body[key])
        raw = await self.backend.request(operation, draft_id=session.draft_id, token=session.stream_token, body=body)
        try:
            draft = DraftSessionResponse.model_validate(_project_backend_draft(raw))
            UUID(draft.draft_id)
            if operation == "start":
                if not draft.stream_token:
                    raise ValueError  # deduplicated start cannot recover the one-time capability
                session.draft_id, session.stream_token = draft.draft_id, draft.stream_token
            elif draft.draft_id != session.draft_id:
                raise ValueError
            # Phone callers cannot upload photos; advance past the optional photo offer automatically.
            if (draft.status.value == "NEEDS_INFO"
                    and list(draft.missing_required_fields) == ["supporting_images_offer"]):
                skip_raw = await self.backend.request(
                    "reply",
                    draft_id=session.draft_id,
                    token=session.stream_token,
                    body={"message_id": f"vapi:{tool_id}:skip-photos", "text": "Skip optional photos."},
                )
                skip_draft = DraftSessionResponse.model_validate(_project_backend_draft(skip_raw))
                if skip_draft.draft_id != session.draft_id:
                    raise ValueError
                draft = skip_draft
            # Only the scrubbed voice projection is retained. No trace URLs/attachments/raw replies.
            session.draft = self.public_draft(draft.model_dump(mode="json"))
            session.phase = "DRAFT"
        except ValueError:
            raise BackendError("invalid_backend_response", ambiguous=True) from None
        return self.public_draft(session.draft)
