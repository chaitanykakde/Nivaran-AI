"""Offline Gemini key rotation. No network."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from nivaran_catalog import gemini_failover


class _Resp:
    def __init__(self, status_code: int):
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            err = RuntimeError(f"HTTP {self.status_code}")
            err.response = self  # type: ignore[attr-defined]
            raise err


def test_gemini_api_keys_keep_primary_then_backup(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "primary-key")
    monkeypatch.setenv("GEMINI_API_KEY_BACKUP", "backup-key")
    monkeypatch.setenv("GEMINI_API_KEYS", "primary-key,backup-key")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY_2", raising=False)
    assert gemini_failover.gemini_api_keys() == ["primary-key", "backup-key"]


def test_post_gemini_fails_over_on_429(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEYS", "exhausted-key,working-key")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY_BACKUP", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    gemini_failover._LAST_GOOD_INDEX = 0
    seen: list[str] = []

    def fake_post(url, json, headers, timeout):
        seen.append(headers["x-goog-api-key"])
        if headers["x-goog-api-key"] == "exhausted-key":
            return _Resp(429)
        return _Resp(200)

    import httpx

    monkeypatch.setattr(httpx, "post", fake_post)
    resp = gemini_failover.post_gemini("https://example.test", json_body={"ok": True}, timeout=1)
    assert resp.status_code == 200
    assert seen == ["exhausted-key", "working-key"]
    assert gemini_failover._LAST_GOOD_INDEX == 1
