"""C1 hardening: PII order, intent gate, bounded taluka, locality, compound."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from domain.classify import classify_all, compound_from_hits, extract_exact_place
from domain.intent import detect_intent
from main import app
from security import embedding_text, scrub

client = TestClient(app)


def _start(text: str, language_code: str | None = None):
    body = {"channel": "WEB", "message_id": str(uuid.uuid4()), "text": text}
    if language_code:
        body["language_code"] = language_code
    r = client.post("/api/intake/session/start", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _reply(start_resp: dict, text: str):
    r = client.post(
        f"/api/intake/session/{start_resp['draft_id']}/reply",
        params={"stream_token": start_resp["stream_token"]},
        json={"message_id": str(uuid.uuid4()), "text": text},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_generic_id_and_phone_scrubbed_before_locality():
    raw = "Water leak near Shivaji Chowk, Nanded. Call me on 9876543210. My id is ABCD1234"
    scrubbed = scrub(raw).scrubbed_text
    assert "[PHONE]" in scrubbed
    assert "[ID]" in scrubbed
    assert "ABCD1234" not in scrubbed
    assert "9876543210" not in scrubbed
    place = extract_exact_place(scrubbed, "Nanded")
    assert place is not None
    assert "ABCD" not in place
    assert "Shivaji Chowk" in place
    embedded = embedding_text(scrubbed)
    assert "[PHONE]" not in embedded
    assert "[ID]" not in embedded


def test_resolution_feedback_is_not_filed_as_fault():
    assert detect_intent("water restored") == "RESOLUTION_FEEDBACK"
    body = _start("The water supply is restored now, thank you")
    assert body["draft_card"]["category_id"] is None
    assert body["status"] == "NEEDS_INFO"
    assert any("resolved" in q.lower() or "closure" in q.lower() or "ठीक" in q or "सुटली" in q
               for q in body["questions"])
    follow = _reply(body, "Shivaji Chowk, Nanded taluka, Nanded district")
    assert follow["draft_card"]["category_id"] is None
    assert follow["status"] == "NEEDS_INFO"


def test_bounded_taluka_then_unmapped_confirm():
    start = _start("Water is leaking near the old temple")
    assert start["status"] == "NEEDS_INFO"
    assert "broad_location_taluka" in start["missing_required_fields"]
    reply = _reply(start, "just file it now")
    assert reply["status"] == "AWAITING_CONFIRM"
    assert reply["draft_card"]["broad_location_taluka"] is None
    assert reply["location_confidence"] == "LOW"
    confirm = client.post(
        f"/api/intake/session/{start['draft_id']}/confirm",
        params={"stream_token": start["stream_token"]},
    )
    assert confirm.status_code == 200, confirm.text
    body = confirm.json()
    assert body["location_confidence"] == "LOW"
    assert body["privacy_mode"]
    assert "triage officer" in (body.get("citizen_message") or "").lower()


def test_clause_bounded_locality_and_parent_slot_reset():
    place = extract_exact_place(
        "Water pipe leaking near Shivaji Chowk, Nanded, since yesterday, call me on [PHONE]"
    )
    assert place is not None
    assert "since" not in place.lower()
    assert "call me" not in place.lower()
    start = _start("Garbage not collected near the bus stand, Mukhed")
    assert start["draft_card"]["broad_location_taluka"] == "Mukhed"
    reply = _reply(start, "sorry it is actually in Hadgaon near the market, Hadgaon taluka, Nanded district")
    assert reply["draft_card"]["broad_location_taluka"] == "Hadgaon"
    locality = (reply["draft_card"]["broad_location_locality"] or "").lower()
    assert "market" in locality
    assert "bus stand" not in locality


def test_compound_water_road_and_streetlight():
    hits = classify_all(
        "Water main burst, the road is damaged, and streetlights are not working near the chowk"
    )
    is_compound, secondary, joint = compound_from_hits(hits)
    assert is_compound is True
    assert joint is True
    assert secondary
    start = _start(
        "Water main burst near Shivaji Chowk Nanded, the road is damaged, and streetlights are not working"
    )
    assert start["draft_card"]["is_compound"] is True
    assert start["draft_card"]["responsible_department_id"] == "D020"


def test_hindi_and_marathi_turn1_landmarks():
    hi = extract_exact_place("शिवाजी चौक के पास पानी का पाइप लीक हो रहा है")
    mr = extract_exact_place("शिवाजी चौकाजवळ पाण्याची पाईप गळती आहे")
    assert hi and "चौक" in hi
    assert mr and ("चौक" in mr or "चौका" in mr)


def test_dispute_guard_rejects_in_review_equivalent_submitted():
    start = _start("Water pipe leaking near the central bus stand, Nanded")
    if start["status"] != "AWAITING_CONFIRM":
        start = _reply(start, "Nanded")
    confirm = client.post(
        f"/api/intake/session/{start['draft_id']}/confirm",
        params={"stream_token": start["stream_token"]},
    ).json()
    blocked = client.post(
        f"/api/grievances/{confirm['grievance_id']}/feedback",
        json={"decision": "DISPUTE", "receipt_token": confirm["receipt_token"]},
    )
    assert blocked.status_code == 409
    assert "resolved" in blocked.json()["detail"].lower()
