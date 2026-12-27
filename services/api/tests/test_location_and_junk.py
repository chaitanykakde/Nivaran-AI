"""Exact-place requirement and junk-input lock (offline)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from domain.classify import extract_exact_place
from guards.junklimit import JunkLimiter, is_unwanted_turn
from main import app

client = TestClient(app)


def test_extract_exact_place_from_ui_reply():
    assert extract_exact_place("near the water tank, Nanded taluka, Nanded district") == "near the water tank"
    assert extract_exact_place("Water pipe leaking near the central bus stand for 2 days") == "central bus stand"
    assert extract_exact_place("near the central bus stand") == "central bus stand"
    assert extract_exact_place("Nanded") is None
    assert extract_exact_place("it is very urgent, please help soon", taluka="Nanded") is None


def test_taluka_only_complaint_asks_for_exact_place():
    r = client.post("/api/intake/session/start", json={
        "channel": "WEB",
        "message_id": str(uuid.uuid4()),
        "text": "water pipe leaking in Mukhed",
    })
    body = r.json()
    assert body["draft_card"]["broad_location_taluka"] == "Mukhed"
    assert "broad_location_locality" in body["missing_required_fields"]
    assert body["status"] == "NEEDS_INFO"
    assert any("exact place" in q.lower() or "सटीक" in q or "नेमके" in q for q in body["questions"])


def test_unwanted_turn_detects_greetings_not_places():
    assert is_unwanted_turn("hi") is True
    assert is_unwanted_turn("hello") is True
    assert is_unwanted_turn("Nanded") is False
    assert is_unwanted_turn("near the bus stand") is False


def test_junk_limiter_blocks_after_six_strikes():
    gate = JunkLimiter(strikes=6, block_seconds=900)
    ip = "203.0.113.9"
    for _ in range(5):
        assert gate.record_junk(ip) is False
        assert gate.is_blocked(ip) is False
    assert gate.record_junk(ip) is True
    assert gate.is_blocked(ip) is True
