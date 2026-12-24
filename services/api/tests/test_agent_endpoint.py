"""Offline test for the AI analyze endpoint (deterministic fallback, agent off)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_analyze_deterministic_fallback_classifies_and_scrubs():
    r = client.post("/api/intake/agent/analyze", json={
        "text": "Water pipe leaking badly, call me on 9876543210",
    })
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["mode"] == "deterministic"          # agent off by default (offline)
    assert b["category_id"] is not None
    assert b["department_id"] is not None
    assert "[PHONE]" in b["scrubbed_text"]        # PII scrubbed before analysis
    assert "9876543210" not in b["scrubbed_text"]


def test_analyze_flags_sensitive_category():
    r = client.post("/api/intake/agent/analyze", json={"text": "a woman is facing harassment near the market"})
    b = r.json()
    assert b["sensitive"] is True
    assert b["privacy_mode"] == "MASKED_RELAY"
    assert b["human_review"] is True
