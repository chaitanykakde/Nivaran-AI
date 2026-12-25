"""Offline DeepSeek key rotation and JSON completion fallback. No network."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from nivaran_catalog import deepseek_client, llm_complete  # noqa: E402


class _Resp:
    def __init__(self, status_code: int, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            err = RuntimeError(f"HTTP {self.status_code}")
            err.response = self  # type: ignore[attr-defined]
            raise err

    def json(self):
        return self._payload


def test_default_hive_deepseek_endpoint_and_model(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    assert deepseek_client.deepseek_chat_url() == "https://api-cdn.thehive.ai/api/v3/chat/completions"
    assert deepseek_client.deepseek_model() == "deepseek-ai/deepseek-v4.1-flash-1214"


def test_deepseek_api_keys_keep_primary_then_backup(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "primary-key")
    monkeypatch.setenv("DEEPSEEK_API_KEY_BACKUP", "backup-key")
    monkeypatch.setenv("DEEPSEEK_API_KEYS", "primary-key,backup-key")
    assert deepseek_client.deepseek_api_keys() == ["primary-key", "backup-key"]


def test_post_deepseek_fails_over_on_429(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEYS", "exhausted-key,working-key")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY_BACKUP", raising=False)
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    deepseek_client._LAST_GOOD_INDEX = 0
    seen: list[str] = []

    def fake_post(url, json, headers, timeout):
        seen.append(headers["Authorization"])
        assert url == "https://api-cdn.thehive.ai/api/v3/chat/completions"
        assert json["model"] == "deepseek-ai/deepseek-v4.1-flash-1214"
        if headers["Authorization"] == "Bearer exhausted-key":
            return _Resp(429)
        return _Resp(200, {"choices": [{"message": {"content": '{"ok":true}'}}]})

    import httpx

    monkeypatch.setattr(httpx, "post", fake_post)
    resp = deepseek_client.post_deepseek_chat("classify this", timeout=1)
    assert resp.status_code == 200
    assert seen == ["Bearer exhausted-key", "Bearer working-key"]
    assert deepseek_client._LAST_GOOD_INDEX == 1


def test_complete_json_text_falls_back_to_gemini(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "bad-deepseek")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key")
    monkeypatch.delenv("DEEPSEEK_API_KEYS", raising=False)
    monkeypatch.delenv("GEMINI_API_KEYS", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    def fake_deepseek(prompt, timeout, model=None, json_mode=True, max_tokens=1024):
        raise RuntimeError("deepseek unavailable")

    class _GeminiResp:
        def json(self):
            return {
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": '{"category_id":"C003"}'}],
                    }
                ]
            }

    monkeypatch.setattr(llm_complete, "post_deepseek_chat", fake_deepseek)
    monkeypatch.setattr(llm_complete, "post_gemini", lambda *a, **k: _GeminiResp())
    text, model = llm_complete.complete_json_text("scrubbed complaint", timeout=1)
    assert text == '{"category_id":"C003"}'
    assert model == llm_complete.gemini_model()
