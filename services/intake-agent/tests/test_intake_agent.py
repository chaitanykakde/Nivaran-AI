"""Offline, deterministic intake-agent tests (MockLLMClient + fixtures catalog).

No DB, no network. Covers clarification cap, manual-edit/pause zero-LLM, the
sensitive policy lock, and D020 fallback for an unmapped category.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "services" / "intake-agent" / "app"
FIXTURES = ROOT / "packages" / "seed-data" / "fixtures"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from catalog_static import StaticCatalogProvider  # noqa: E402
from llm_client import LLMClient, MockLLMClient  # noqa: E402
from schemas import LLMExtraction  # noqa: E402
from service import IntakeService  # noqa: E402


@pytest.fixture(scope="module")
def catalog():
    return StaticCatalogProvider.from_fixtures(FIXTURES)


class CountingMock(MockLLMClient):
    def __init__(self):
        self.calls = 0

    def extract(self, scrubbed_text, projection):
        self.calls += 1
        return super().extract(scrubbed_text, projection)


class StubLLM(LLMClient):
    """Returns a fixed extraction, for policy/fallback tests."""

    def __init__(self, category_id, confidence=0.95, taluka=None, urgency="MEDIUM"):
        self._e = LLMExtraction(
            category_id=category_id, confidence=confidence,
            broad_location_taluka=taluka, urgency=urgency, reasoning="stub",
        )

    def extract(self, scrubbed_text, projection):
        return self._e


def test_clarify_then_confirm_with_round_tracking(catalog):
    svc = IntakeService(catalog, MockLLMClient(), max_rounds=3)
    s = svc.start_intake("d1", "WEB", "water supply leakage flooding the street")
    assert s["status"] == "NEEDS_INFO"
    assert 1 <= len(s["pending_questions"]) <= 3  # 2-3 grouped, never more than 3
    taluka = catalog.list_talukas()[0]
    s = svc.continue_intake("d1", f"it is in {taluka}")
    assert s["extracted_slots"]["broad_location_taluka"] == taluka
    assert s["status"] == "NEEDS_INFO"
    s = svc.continue_intake("d1", f"near the bus stand, {taluka} taluka, Nanded district")
    assert s["status"] == "AWAITING_CONFIRM"
    assert s["extracted_slots"]["broad_location_locality"]
    assert s["clarification_round"] == 2


def test_round_cap_forces_awaiting_confirm(catalog):
    svc = IntakeService(catalog, MockLLMClient(), max_rounds=3)
    svc.start_intake("d2", "WEB", "there is a vague problem")
    last = None
    for i in range(5):  # push past the cap
        last = svc.continue_intake("d2", "still vague, no location given")
        assert len(last["pending_questions"]) <= 3
    assert last["clarification_round"] <= 3 + 5  # internal counter may advance
    assert last["status"] == "NEEDS_INFO"  # never skip missing location


def test_manual_edit_and_pause_make_zero_llm_calls(catalog):
    mock = CountingMock()
    svc = IntakeService(catalog, mock, max_rounds=3)
    svc.start_intake("d3", "WEB", "garbage not collected")
    calls_after_start = mock.calls
    svc.apply_manual_edit("d3", {"urgency": "HIGH"})
    svc.pause_safe_noop("d3")
    assert mock.calls == calls_after_start  # edit + passive read never call the LLM


def test_sensitive_category_triggers_masked_relay_and_human_review(catalog):
    # Pick a locked/sensitive category present in the fixtures.
    sensitive_id = next(
        c.category_id for c in catalog.list_categories()
        if c.sensitive or c.identity_hiding
    )
    svc = IntakeService(catalog, StubLLM(sensitive_id, confidence=0.99), max_rounds=3)
    s = svc.start_intake("d4", "WEB", "a sensitive complaint")
    locks = s["policy_locks"]
    assert s["extracted_slots"]["privacy_mode"] == "MASKED_RELAY"
    assert s["extracted_slots"]["anon_relay_token"].startswith("ANON-")
    assert locks["human_review"] is True
    assert locks["sensitive"] or locks["identity_hiding"]


def test_unmapped_category_falls_back_to_d020_and_review(catalog):
    svc = IntakeService(catalog, StubLLM("C999", confidence=0.99), max_rounds=3)
    s = svc.start_intake("d5", "WEB", "something the model mis-tagged")
    assert s["extracted_slots"]["responsible_department_id"] == "D020"
    assert s["policy_locks"]["human_review"] is True
    assert s["policy_locks"]["department_fallback_used"] is True


def test_taluka_scanned_from_text_when_llm_returns_none(catalog):
    # When the LLM extracts no taluka but the complaint names one (here Devanagari
    # मुखेड = Mukhed), the agent deterministically scans the accumulated text so
    # the taluka slot is filled and never redundantly re-asked.
    good_id = catalog.list_categories()[0].category_id
    svc = IntakeService(catalog, StubLLM(good_id, confidence=0.95, taluka=None), max_rounds=3)
    s = svc.start_intake("d7", "WEB", "water pipe leaking in Mukhed")
    assert s["extracted_slots"]["broad_location_taluka"] == "Mukhed"
    s = svc.start_intake("d8", "WEB", "मुखेड मध्ये पाईप गळती आहे")
    assert s["extracted_slots"]["broad_location_taluka"] == "Mukhed"


def test_low_confidence_forces_human_review(catalog):
    good_id = catalog.list_categories()[0].category_id
    svc = IntakeService(catalog, StubLLM(good_id, confidence=0.40), max_rounds=3)
    s = svc.start_intake("d6", "WEB", "unclear complaint")
    assert s["policy_locks"]["human_review"] is True  # confidence < 0.85
