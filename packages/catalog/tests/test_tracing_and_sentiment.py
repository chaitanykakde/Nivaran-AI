"""Tracing stays off without keys and never leaks PII; sentiment is multilingual."""

from __future__ import annotations

import pytest

from nivaran_catalog import tracing
from nivaran_catalog.pii_scrubber import scrub_text
from nivaran_catalog.provider import CatalogProvider
from nivaran_catalog.sentiment import classify_sentiment, normalize_sentiment


@pytest.fixture
def sent(monkeypatch):
    from contextlib import contextmanager

    observed = []

    class Client:
        @contextmanager
        def start_as_current_observation(self, **fields):
            observed.append(fields)
            yield

        def get_trace_url(self, *, trace_id):
            return f"https://trace.example/project/example/traces/{trace_id}"

    monkeypatch.setattr(tracing, "_client", lambda *_: Client())
    return observed


def _enable(monkeypatch):
    monkeypatch.setenv("LANGFUSE_ENABLED", "1")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("LANGFUSE_HOST", "https://trace.example/")


def test_disabled_without_keys(monkeypatch, sent):
    monkeypatch.setenv("LANGFUSE_ENABLED", "1")
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    assert tracing.record_span("d1", "x", input={"a": 1}) is None
    assert sent == []


def test_all_stages_share_one_trace_and_are_scrubbed(monkeypatch, sent):
    _enable(monkeypatch)
    first = tracing.record_span("d1", "intake", input={"scrubbed_text": "call 9876543210", "address": "Lane 4"})
    second = tracing.record_span("d1", "routing", output={"lane": "AI_LANE"})
    assert first == second and first.startswith("https://trace.example/project/example/traces/")
    span = sent[0]
    assert "9876543210" not in str(span) and "Lane 4" not in str(span)
    assert sent[0]["trace_context"] == sent[1]["trace_context"]


def test_sensitive_free_text_is_withheld(monkeypatch, sent):
    _enable(monkeypatch)
    tracing.record_span("d2", "intake", input={"scrubbed_text": "private story"},
                        output={"tools": [{"arguments": {"q": "private story"}}]}, sensitive=True)
    assert "private story" not in str(sent)


@pytest.mark.parametrize("text,label", [
    ("Street light is off near the school", "CALM"),
    ("I am worried, the open drain is dangerous", "CONCERNED"),
    ("Nobody is listening, complained many times", "FRUSTRATED"),
    ("कोई नहीं सुनता, बार-बार शिकायत की", "FRUSTRATED"),
    ("मला भीती वाटते, धमकी दिली", "DISTRESSED"),
])
def test_sentiment(text, label):
    assert classify_sentiment(text) == label


def test_sentiment_rejects_unknown_labels():
    assert normalize_sentiment("calm") == "CALM"
    assert normalize_sentiment("HAPPY") is None


def test_address_redaction_does_not_cut_words():
    out = scrub_text("Ward 12 near tank overflowing water, daily")
    assert out == "[ADDR_REF], daily" or "[ADDR_REF] " in out


def test_every_protected_category_is_locked():
    import csv
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "seed-data" / "fixtures" / "grievance_category_master.csv"
    catalog = CatalogProvider()
    with path.open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 30
    for row in rows:
        protected = "true" in (row["sensitive"].lower(), row["identity_hiding"].lower()) or (
            row["auto_resolution_allowed"].lower() == "false"
        )
        assert catalog.category(row["category_id"]).locked is protected, row["category_id"]


def test_onboarding_public_key_without_prefix_reaches_sdk(monkeypatch, sent):
    _enable(monkeypatch)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "unprefixed-onboarding-value")
    assert tracing.record_span("draft", "routing.decide")
    assert len(sent) == 1


def test_four_component_observations_share_a_trace_with_two_agents(monkeypatch, sent):
    _enable(monkeypatch)
    stages = (
        ("intake.turn", "agent"),
        ("enrichment.rag_and_cluster", "retriever"),
        ("routing.decide", "span"),
        ("resolution.agent_result", "agent"),
    )
    for name, kind in stages:
        tracing.record_span("synthetic-four-component-check", name, as_type=kind)
    assert [entry["as_type"] for entry in sent] == ["agent", "retriever", "span", "agent"]
    assert len({entry["trace_context"]["trace_id"] for entry in sent}) == 1
