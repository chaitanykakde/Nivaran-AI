"""Stage 4 — API Flow (end-to-end via FastAPI TestClient).

start -> reply (2-3 question cap) -> confirm (#GRV + grievance.submitted + one-time
receipt_token) -> read-only status -> feedback (Confirm/Dispute).
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from main import app
from deps import get_publisher, get_repo
from nivaran_contracts import GrievanceStatus

client = TestClient(app)

GRV_RE = re.compile(r"^GRV-\d{4}-\d{6}$")


def _start(text="Water pipe leaking near the central bus stand for 2 days", mid="m-start"):
    return client.post("/api/intake/session/start", json={
        "channel": "WEB", "message_id": mid, "text": text,
    })


def test_full_happy_path_flow():
    # 1) start -> NEEDS_INFO with a one-time stream_token and grouped questions
    r = _start(mid="flow-1")
    assert r.status_code == 200, r.text
    body = r.json()
    draft_id = body["draft_id"]
    token = body["stream_token"]
    assert token and body["status"] == "NEEDS_INFO"
    assert 1 <= len(body["questions"]) <= 3           # 2-3 grouped questions, never >3
    assert body["draft_card"]["category_id"] == "C003"  # water pipe leak -> Pipeline leakage

    # 2) reply with taluka + exact place -> AWAITING_CONFIRM, no more questions
    r = client.post(f"/api/intake/session/{draft_id}/reply?stream_token={token}", json={
        "message_id": "flow-1-r", "text": "central bus stand, Nanded taluka, Nanded district",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "AWAITING_CONFIRM"
    assert body["questions"] == []
    assert body["draft_card"]["broad_location_taluka"] == "Nanded"
    assert body["draft_card"]["broad_location_locality"]

    # 3) confirm -> #GRV + one-time receipt + SUBMITTED, and SQS handoff published
    r = client.post(f"/api/intake/session/{draft_id}/confirm?stream_token={token}")
    assert r.status_code == 200, r.text
    commit = r.json()
    grv = commit["grievance_id"]
    assert GRV_RE.match(grv)
    assert commit["status"] == "SUBMITTED"
    assert commit["receipt_token"]
    published = get_publisher().published[-1]
    assert published.event_type == "grievance.submitted"
    assert published.payload.grievance_id == grv

    # 4) token is revoked after SUBMITTED -> a re-confirm is rejected and can
    #    never create a duplicate grievance (stronger than idempotent replay)
    before = len(get_publisher().published)
    r2 = client.post(f"/api/intake/session/{draft_id}/confirm?stream_token={token}")
    assert r2.status_code == 401
    assert len(get_publisher().published) == before  # nothing new published

    # 5) public read-only status lookup (no token, no identity)
    r = client.get(f"/api/grievances/{grv}")
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["grievance_id"] == grv and st["status"] == "SUBMITTED"
    assert "session_user_ref" not in st

    # 6) feedback requires both authorization and a completed department action.
    r = client.post(f"/api/grievances/{grv}/feedback", json={"decision": "CONFIRM"})
    assert r.status_code == 403
    r = client.post(f"/api/grievances/{grv}/feedback", json={
        "decision": "CONFIRM", "receipt_token": commit["receipt_token"],
    })
    assert r.status_code == 409, r.text
    repo = get_repo()
    grievance = repo.get_grievance(grv)
    grievance.status = GrievanceStatus.RESOLVED_PENDING_ACK
    repo.save_grievance(grievance)
    r = client.post(f"/api/grievances/{grv}/feedback", json={
        "decision": "CONFIRM", "receipt_token": commit["receipt_token"],
    })
    assert r.json()["status"] == "CLOSED"


def test_reply_requires_stream_token():
    r = _start(mid="flow-2")
    draft_id = r.json()["draft_id"]
    # No token -> 401
    r = client.post(f"/api/intake/session/{draft_id}/reply", json={
        "message_id": "flow-2-r", "text": "near Nanded",
    })
    assert r.status_code == 401


def test_start_is_idempotent_by_channel_message_id():
    r1 = client.post("/api/intake/session/start", json={
        "channel": "WEB", "message_id": "dup-key", "text": "garbage not collected",
    })
    r2 = client.post("/api/intake/session/start", json={
        "channel": "WEB", "message_id": "dup-key", "text": "garbage not collected",
    })
    assert r1.json()["draft_id"] == r2.json()["draft_id"]
    assert r2.json()["stream_token"] is None  # token issued once, on first start only


def test_clarification_rounds_capped_at_three():
    # A classified complaint (water) that keeps missing its location: the taluka
    # slot cap forces readiness after <=3 rounds.
    r = _start(mid="cap-1", text="water supply has stopped completely")
    draft_id = r.json()["draft_id"]
    token = r.json()["stream_token"]
    assert r.json()["draft_card"]["category_id"] == "C004"
    last = None
    for i in range(5):  # push well past the old cap
        last = client.post(f"/api/intake/session/{draft_id}/reply?stream_token={token}", json={
            "message_id": f"cap-1-{i}", "text": "it is still happening, not sure of the area",
        }).json()
    assert last["status"] == "NEEDS_INFO"  # never skip exact location
    assert "broad_location_locality" in last["missing_required_fields"]
    blocked = client.post(f"/api/intake/session/{draft_id}/confirm?stream_token={token}")
    assert blocked.status_code == 409


def test_taluka_in_initial_complaint_is_autofilled_without_reasking():
    # A complaint that ALREADY names its taluka must NOT be asked for it again:
    # the taluka slot is auto-filled and the draft goes straight to confirm.
    r = _start(mid="taluka-en", text="water pipe leaking in Mukhed near Gandhi Nagar")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["draft_card"]["category_id"] == "C003"
    assert body["draft_card"]["broad_location_taluka"] == "Mukhed"
    # The optional locality is captured too (never gates confirm).
    assert body["draft_card"]["broad_location_locality"] == "Gandhi Nagar"
    assert body["status"] == "AWAITING_CONFIRM"
    assert body["questions"] == []
    assert "broad_location_taluka" not in body["missing_required_fields"]


def test_taluka_in_marathi_complaint_is_autofilled_without_reasking():
    # Devanagari (mr) taluka spelling must be recognised too — citizens rarely
    # write the taluka in English — so the agent never re-asks for a named place.
    r = client.post("/api/intake/session/start", json={
        "channel": "WEB", "message_id": "taluka-mr", "language_code": "mr",
        "text": "मुखेड मध्ये पाण्याची पाईप गळती आहे",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["draft_card"]["category_id"] == "C003"
    assert body["draft_card"]["broad_location_taluka"] == "Mukhed"
    assert body["status"] == "NEEDS_INFO"
    assert "broad_location_locality" in body["missing_required_fields"]
    assert body["questions"]


def test_taluka_named_in_a_reply_is_autofilled():
    # Taluka supplied in a reply (not the first message) is captured just as well.
    r = _start(mid="taluka-reply", text="streetlight not working on our street")
    draft_id = r.json()["draft_id"]
    token = r.json()["stream_token"]
    assert r.json()["status"] == "NEEDS_INFO"
    body = client.post(
        f"/api/intake/session/{draft_id}/reply?stream_token={token}",
        json={"message_id": "taluka-reply-r", "text": "it is in Degloor"},
    ).json()
    assert body["draft_card"]["broad_location_taluka"] == "Degloor"
    assert body["status"] == "NEEDS_INFO"
    assert "broad_location_locality" in body["missing_required_fields"]
    body = client.post(
        f"/api/intake/session/{draft_id}/reply?stream_token={token}",
        json={"message_id": "taluka-reply-place", "text": "near the central bus stand, Degloor taluka, Nanded district"},
    ).json()
    assert body["status"] == "AWAITING_CONFIRM"
    assert body["draft_card"]["broad_location_locality"]


def test_junk_input_never_becomes_a_grievance():
    # Gibberish / non-civic text has no category -> the agent keeps asking for a
    # proper description and never reaches AWAITING_CONFIRM (no false grievances).
    r = _start(mid="junk-1", text="asdfgh qwerty zxcv")
    draft_id = r.json()["draft_id"]
    token = r.json()["stream_token"]
    assert r.json()["status"] == "NEEDS_INFO"
    assert r.json()["draft_card"]["category_id"] is None
    for i in range(5):
        last = client.post(f"/api/intake/session/{draft_id}/reply?stream_token={token}", json={
            "message_id": f"junk-1-{i}", "text": "blah blah something near Nanded",
        }).json()
    assert last["status"] == "NEEDS_INFO"          # still no civic category
    assert last["draft_card"]["category_id"] is None
    # Confirming an un-categorized draft is rejected.
    c = client.post(f"/api/intake/session/{draft_id}/confirm?stream_token={token}")
    assert c.status_code == 409
