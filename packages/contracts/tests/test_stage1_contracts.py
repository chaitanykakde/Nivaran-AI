"""Stage 1 — Contracts & Hashing.

SHA-256 token hashing/verification, InboundEvent normalization, enum/FK rules.
nivaran_contracts is installed (editable), so no path setup is needed.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

import nivaran_contracts as nc


# --- hashing --------------------------------------------------------------

def test_hash_token_is_sha256_hex_and_deterministic():
    h1 = nc.hash_token("stream-abc")
    h2 = nc.hash_token("stream-abc")
    assert h1 == h2
    assert len(h1) == nc.TOKEN_HASH_LEN == 64
    assert all(c in "0123456789abcdef" for c in h1)


def test_verify_token_constant_time_true_false():
    raw = nc.generate_token()
    stored = nc.hash_token(raw)
    assert nc.verify_token(raw, stored) is True
    assert nc.verify_token("wrong", stored) is False
    assert nc.verify_token("", stored) is False


def test_generate_token_is_unique():
    assert nc.generate_token() != nc.generate_token()


def test_blind_relay_alias_format():
    alias = nc.generate_blind_relay_alias()
    assert alias.startswith("ANON-")
    assert len(alias) > len("ANON-")


# --- InboundEvent normalization ------------------------------------------

def test_inbound_event_defaults_and_idempotency_key():
    e = nc.InboundEvent(channel="WEB", message_id="msg_01", text="water leak")
    assert e.schema_version == "1.0"
    assert e.transcript_source == nc.TranscriptSource.CLIENT_STT
    assert e.channel == nc.Channel.WEB
    assert e.idempotency_key == "WEB:msg_01"
    assert e.auth_context.is_authenticated is False
    assert e.media_refs == []


def test_inbound_event_rejects_unknown_field():
    with pytest.raises(ValidationError):
        nc.InboundEvent(channel="WEB", message_id="m", surprise="x")


def test_inbound_event_rejects_bad_channel():
    with pytest.raises(ValidationError):
        nc.InboundEvent(channel="SMS", message_id="m")


# --- enum / FK rules ------------------------------------------------------

def test_category_and_department_code_ranges():
    assert len(nc.CATEGORY_CODES) == 30
    assert len(nc.DEPARTMENT_CODES) == 20
    assert "C001" in nc.CATEGORY_CODES and "C030" in nc.CATEGORY_CODES
    assert "D001" in nc.DEPARTMENT_CODES and "D020" in nc.DEPARTMENT_CODES
    assert str(nc.FALLBACK_DEPARTMENT_CODE) == "D020"


def test_enum_string_values_are_uppercase_canonical():
    assert [c.value for c in nc.Channel] == ["WEB", "APP", "WHATSAPP", "EMAIL", "TELEGRAM", "MCP", "VOICE"]
    assert nc.PrivacyMode.MASKED_RELAY.value == "MASKED_RELAY"
    assert nc.DraftStatus.AWAITING_CONFIRM.value == "AWAITING_CONFIRM"
    assert nc.GrievanceStatus.SUBMITTED.value == "SUBMITTED"


def test_sqs_payload_enforces_valid_codes():
    ok = nc.GrievanceSubmittedPayload(
        grievance_id="GRV-2026-000001", draft_id="d1",
        category_id="C004", department_id="D003",
    )
    assert ok.category_id == nc.CategoryCode["C004"]
    with pytest.raises(ValidationError):
        nc.GrievanceSubmittedPayload(
            grievance_id="GRV-2026-000001", draft_id="d1",
            category_id="C999", department_id="D003",
        )


def test_grievance_submitted_event_envelope_defaults():
    ev = nc.GrievanceSubmittedEvent(
        payload=nc.GrievanceSubmittedPayload(
            grievance_id="GRV-2026-000001", draft_id="d1",
            category_id="C004", department_id="D003",
        )
    )
    assert ev.event_type == nc.EVENT_TYPE_GRIEVANCE_SUBMITTED == "grievance.submitted"
    assert ev.schema_version == "1.0"
    assert ev.event_id.startswith("evt_")
