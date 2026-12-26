"""Stage 3 — PII Scrubber & Guards.

Redaction before AI payload, idempotency dedup, guest dispute rejection without a
valid receipt_token, and logged-in bypass.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from nivaran_contracts import (
    AiSystemAuditPayload,
    FeedbackRequest,
    GrievanceStatus,
    PrivacyMode,
    ReplyRequest,
    StartSessionRequest,
)

from domain.draft_service import DraftService, DraftServiceError
from domain.publisher import InMemoryPublisher
from domain.repository import InMemoryRepository
from guards.idempotency import IdempotencyGuard
from guards.receipt import require_receipt_or_login
from security import scrub


# --- deterministic PII scrubber ------------------------------------------

def test_scrub_replaces_each_pii_type_with_typed_placeholder():
    r = scrub("call 9876543210 or me@test.com, PAN ABCDE1234F, aadhaar 1234 5678 9012, flat no 12")
    s = r.scrubbed_text
    assert "[PHONE]" in s
    assert "[EMAIL]" in s and "[PAN]" in s and "[AADHAAR]" in s
    assert "[ADDR_REF]" in s
    assert "9876543210" not in s and "me@test.com" not in s and "ABCDE1234F" not in s


def test_scrub_is_deterministic():
    text = "reach me at 9876543210"
    assert scrub(text).scrubbed_text == scrub(text).scrubbed_text


def test_ai_payload_carries_only_scrubbed_input():
    raw = "bribe reported, call 9876543210"
    scrubbed = scrub(raw).scrubbed_text
    payload = AiSystemAuditPayload(action="draft.started", scrubbed_input=scrubbed)
    assert "9876543210" not in (payload.scrubbed_input or "")
    assert "[PHONE]" in payload.scrubbed_input


# --- idempotency guard ----------------------------------------------------

def test_idempotency_guard_runs_once():
    guard = IdempotencyGuard()
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        return "result"

    assert guard.run_once("k1", fn) == "result"
    assert guard.run_once("k1", fn) == "result"
    assert calls["n"] == 1  # second call served from cache


# --- receipt guard: guest vs login ---------------------------------------

def _new_service():
    return DraftService(InMemoryRepository(), InMemoryPublisher())


def test_guest_feedback_without_receipt_is_rejected():
    svc = _new_service()
    repo = svc._repo  # type: ignore[attr-defined]
    with pytest.raises(HTTPException) as ei:
        require_receipt_or_login(repo, "GRV-2026-000001", None, is_authenticated=False)
    assert ei.value.status_code == 403


def test_logged_in_query_flag_does_not_bypass_receipt():
    svc = _new_service()
    with pytest.raises(HTTPException) as ei:
        require_receipt_or_login(svc._repo, "GRV-2026-000001", None, is_authenticated=True)  # type: ignore
    assert ei.value.status_code == 403


def test_service_guest_dispute_rejected_without_valid_receipt():
    svc = _new_service()
    # Drive a full commit to get a real grievance, then dispute with a wrong token.
    start = svc.start_session(StartSessionRequest(channel="WEB", message_id="m1", text="water leak near the central bus stand"))
    draft = svc._repo.get_draft(start.draft_id)  # type: ignore
    svc.reply(draft, ReplyRequest(message_id="m2", text="Nanded"))
    commit = svc.confirm(draft)
    with pytest.raises(DraftServiceError) as ei:
        svc.feedback(commit.grievance_id, FeedbackRequest(decision="DISPUTE", receipt_token="bad"),
                     is_authenticated=False)
    assert ei.value.status_code == 403
    with pytest.raises(DraftServiceError) as blocked:
        svc.feedback(
            commit.grievance_id,
            FeedbackRequest(decision="DISPUTE", receipt_token=commit.receipt_token),
            is_authenticated=False,
        )
    assert blocked.value.status_code == 409
    grievance = svc._repo.get_grievance(commit.grievance_id)  # type: ignore
    grievance.status = GrievanceStatus.RESOLVED
    svc._repo.save_grievance(grievance)
    ok = svc.feedback(commit.grievance_id, FeedbackRequest(decision="DISPUTE", receipt_token=commit.receipt_token),
                      is_authenticated=False)
    assert ok.accepted is True


# --- privacy rule hierarchy ----------------------------------------------

def test_sensitive_category_forces_masked_relay_even_when_authenticated():
    svc = _new_service()
    resp = svc.start_session(StartSessionRequest(
        channel="WEB", message_id="m9", text="a woman is being harassed by a neighbour",
        is_authenticated=True,
    ))
    assert resp.draft_card.privacy_mode == PrivacyMode.MASKED_RELAY
    assert resp.draft_card.anon_relay_token and resp.draft_card.anon_relay_token.startswith("ANON-")
