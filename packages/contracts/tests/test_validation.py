"""Pre-LLM input validation (contracts)."""

from __future__ import annotations

import pytest

from nivaran_contracts.validation import validate_complaint_text


@pytest.mark.parametrize("text", ["", "   ", "hi", "hey", "hello", "ok", "thanks", "yo", "test", "asdf", "hmm"])
def test_trivial_or_short_is_invalid(text):
    ok, reason = validate_complaint_text(text)
    assert ok is False
    assert reason


@pytest.mark.parametrize("text", ["water leak", "no streetlight", "garbage dump"])
def test_short_real_complaints_still_pass(text):
    ok, _ = validate_complaint_text(text)
    assert ok is True


@pytest.mark.parametrize("text", [
    "Water pipe leaking near the market for two days",
    "Street light not working on our lane in the evening",
    "Garbage not collected and the drain is blocked",
])
def test_real_complaints_are_valid(text):
    ok, reason = validate_complaint_text(text)
    assert ok is True
    assert reason is None
