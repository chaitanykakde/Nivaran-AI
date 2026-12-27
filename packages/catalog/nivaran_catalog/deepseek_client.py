"""DeepSeek Chat Completions client. Never log API keys.

Default host is The Hive OpenAI-compatible gateway, which serves DeepSeek models.
Official DeepSeek remains available by setting DEEPSEEK_BASE_URL=https://api.deepseek.com
and DEEPSEEK_MODEL=deepseek-v4-pro.
"""

from __future__ import annotations

import os
from typing import Any

DEFAULT_DEEPSEEK_BASE_URL = "https://api-cdn.thehive.ai/api/v3"
DEFAULT_DEEPSEEK_MODEL = "deepseek-ai/deepseek-v4.1-flash-1214"

_LAST_GOOD_INDEX = 0


def deepseek_api_keys() -> list[str]:
    """Return unique DeepSeek keys in priority order. Never log these values."""
    ordered: list[str] = []
    raw_lists = [
        os.environ.get("DEEPSEEK_API_KEYS", ""),
        os.environ.get("DEEPSEEK_API_KEY", ""),
        os.environ.get("DEEPSEEK_API_KEY_BACKUP", ""),
    ]
    for raw in raw_lists:
        for part in raw.split(","):
            key = part.strip()
            if key and key not in ordered:
                ordered.append(key)
    return ordered


def deepseek_base_url() -> str:
    return (os.environ.get("DEEPSEEK_BASE_URL") or DEFAULT_DEEPSEEK_BASE_URL).strip().rstrip("/")


def deepseek_chat_url() -> str:
    return f"{deepseek_base_url()}/chat/completions"


def deepseek_model() -> str:
    return (os.environ.get("DEEPSEEK_MODEL") or DEFAULT_DEEPSEEK_MODEL).strip()


def _thinking_disabled() -> bool:
    raw = (os.environ.get("DEEPSEEK_THINKING") or "0").strip().lower()
    return raw not in {"1", "true", "yes", "on", "enabled"}


def _is_hive_host() -> bool:
    return "thehive.ai" in deepseek_base_url()


def _should_failover(exc: Exception) -> bool:
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status in {401, 403, 405, 408, 409, 429, 500, 502, 503, 504}:
        return True
    text = str(exc).lower()
    return any(
        token in text
        for token in ("429", "quota", "rate", "timeout", "unavailable", "401", "403", "405")
    )


def post_deepseek_chat(
    prompt: str,
    *,
    timeout: float,
    model: str | None = None,
    json_mode: bool = True,
    max_tokens: int = 1024,
    images: tuple[str, ...] = (),
):
    """POST a JSON chat completion, rotating keys on quota/auth failure."""
    import httpx

    keys = deepseek_api_keys()
    if not keys:
        raise RuntimeError("DEEPSEEK_API_KEY / DEEPSEEK_API_KEYS is not set")

    thinking_off = _thinking_disabled()
    body: dict[str, Any] = {
        "model": model or deepseek_model(),
        "messages": [
            {
                "role": "system",
                "content": "Return a single JSON object only. Do not wrap it in markdown.",
            },
            {"role": "user", "content": (
                [{"type":"text","text":prompt}, *[
                    {"type":"image_url","image_url":{"url":image}} for image in images
                ]] if images else prompt
            )},
        ],
        "stream": False,
        "max_tokens": max_tokens,
    }
    if _is_hive_host():
        body["reasoning_effort"] = "none" if thinking_off else "high"
    else:
        body["thinking"] = {"type": "disabled" if thinking_off else "enabled"}
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    global _LAST_GOOD_INDEX
    start = _LAST_GOOD_INDEX % len(keys)
    order = list(range(start, len(keys))) + list(range(0, start))
    last: Exception | None = None
    chat_url = deepseek_chat_url()
    for idx in order:
        headers = {
            "Authorization": f"Bearer {keys[idx]}",
            "content-type": "application/json",
        }
        try:
            resp = httpx.post(chat_url, json=body, headers=headers, timeout=timeout)
            resp.raise_for_status()
            _LAST_GOOD_INDEX = idx
            return resp
        except Exception as exc:  # noqa: BLE001 - rotate on quota/auth/transport failure
            last = exc
            if not _should_failover(exc) and idx == order[-1]:
                break
            continue
    raise RuntimeError(f"all DeepSeek API keys failed: {last}")


def deepseek_message_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return str(message.get("content") or "").strip()


__all__ = [
    "DEFAULT_DEEPSEEK_BASE_URL",
    "DEFAULT_DEEPSEEK_MODEL",
    "deepseek_api_keys",
    "deepseek_base_url",
    "deepseek_chat_url",
    "deepseek_message_text",
    "deepseek_model",
    "post_deepseek_chat",
]
