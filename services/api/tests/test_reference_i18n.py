"""Public reference endpoints + multilingual (en/hi/mr) clarification behavior."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _start(text: str, language_code: str | None = None):
    body = {"channel": "WEB", "message_id": str(uuid.uuid4()), "text": text}
    if language_code:
        body["language_code"] = language_code
    return client.post("/api/intake/session/start", json=body).json()


def test_reference_talukas():
    data = client.get("/api/reference/talukas").json()
    assert "Nanded" in data["talukas"]
    assert len(data["talukas"]) == 16


def test_reference_categories():
    cats = client.get("/api/reference/categories").json()["categories"]
    assert len(cats) == 30
    by_id = {c["category_id"]: c for c in cats}
    assert by_id["C017"]["sensitive"] is True  # women safety -> sensitive
    assert by_id["C001"]["sensitive"] is False


def test_marathi_greeting_asks_description_in_marathi():
    r = _start("नमस्कार", "mr")
    assert r["status"] == "NEEDS_INFO"
    assert r["draft_card"]["category_id"] is None
    assert "तक्रार" in r["questions"][0]  # Marathi describe prompt


def test_hindi_complaint_missing_taluka_asks_in_hindi():
    r = _start("water pipe leaking badly", "hi")
    assert "broad_location_taluka" in r["missing_required_fields"]
    assert "तालुका" in r["questions"][0]  # Hindi taluka prompt


def test_unknown_language_falls_back_to_english():
    r = _start("hi", "fr")
    assert "describe your grievance" in r["questions"][0]


def test_analyze_localized_describe():
    r = client.post("/api/intake/agent/analyze", json={"text": "hey", "language": "mr"}).json()
    assert r["mode"] == "needs_more_info"
    assert "तक्रार" in r["questions"][0]
