"""Gemini embedding retries use backoff and retry 429s."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "services" / "workers"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from embeddings import GeminiEmbeddingProvider, _retryable_embed_error


class _Resp:
    def __init__(self, status_code: int):
        self.status_code = status_code


def test_429_is_retryable():
    err = RuntimeError("HTTP 429")
    err.response = _Resp(429)  # type: ignore[attr-defined]
    assert _retryable_embed_error(err) is True


def test_embed_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    class _Ok:
        def json(self):
            return {"embedding": {"values": [0.1, 0.2]}}

    def fake_post(url, json_body, timeout, extra_headers=None):
        calls["n"] += 1
        if calls["n"] < 3:
            err = RuntimeError("429 quota")
            err.response = _Resp(429)  # type: ignore[attr-defined]
            raise err
        return _Ok()

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("EMBEDDING_RETRY_BASE_SECONDS", "0")
    monkeypatch.setattr("nivaran_catalog.gemini_failover.post_gemini", fake_post)
    monkeypatch.setattr("nivaran_catalog.gemini_failover.gemini_api_keys", lambda: ["k"])
    provider = GeminiEmbeddingProvider(dim=2, timeout=1, max_retries=4)
    vec = provider.embed("tank overflow")
    assert calls["n"] == 3
    assert len(vec) == 2
