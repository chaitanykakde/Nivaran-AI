"""Offline DeepSeek-primary / Gemini-fallback client wiring. No network."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "services" / "intake-agent" / "app"
CATALOG = ROOT / "packages" / "catalog"
CONTRACTS = ROOT / "packages" / "contracts"
for extra in (APP, CATALOG, CONTRACTS):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from llm_client import FallbackLLMClient, LLMError, build_llm_client  # noqa: E402
from schemas import LLMExtraction  # noqa: E402


PROJECTION = {
    "categories": [{"category_id": "C003", "label": "Water Supply / Pipeline leakage"}],
    "talukas": ["Nanded"],
}


def test_build_llm_client_deepseek_uses_fallback(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-key")
    client = build_llm_client()
    assert isinstance(client, FallbackLLMClient)


def test_fallback_uses_gemini_when_deepseek_fails(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-key")
    client = FallbackLLMClient(max_retries=0)

    def boom(*_a, **_k):
        raise LLMError("deepseek down")

    def gemini_ok(scrubbed_text, projection):
        return LLMExtraction(category_id="C003", confidence=0.9, reasoning="gemini fallback")

    monkeypatch.setattr(client._deepseek, "extract", boom)
    monkeypatch.setattr(client._gemini, "extract", gemini_ok)
    result = client.extract("pipeline leak in Nanded", PROJECTION)
    assert result.category_id == "C003"
    assert client.model == client._gemini.model
