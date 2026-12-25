"""Primary DeepSeek completion with Gemini fallback. PII must already be scrubbed."""

from __future__ import annotations

import os
from typing import Any

from .deepseek_client import (
    deepseek_api_keys,
    deepseek_message_text,
    deepseek_model,
    post_deepseek_chat,
)
from .gemini_failover import gemini_api_keys, post_gemini

GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


def gemini_model() -> str:
    return (os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()


def gemini_interactions_text(payload: dict[str, Any]) -> str:
    texts: list[str] = []
    for step in payload.get("steps", []):
        if step.get("type") == "model_output":
            for part in step.get("content", []):
                if part.get("type") == "text" and part.get("text"):
                    texts.append(part["text"])
    if texts:
        return "".join(texts).strip()
    # generateContent-shaped fallback, used only if a caller still hits that API.
    try:
        return str(payload["candidates"][0]["content"]["parts"][0]["text"]).strip()
    except Exception:
        return ""


def complete_json_text(prompt: str, *, timeout: float) -> tuple[str, str]:
    """Return ``(model_text, model_id)``. DeepSeek first, then Gemini.

    Raises RuntimeError if every configured provider fails.
    """
    errors: list[str] = []
    if deepseek_api_keys():
        try:
            resp = post_deepseek_chat(prompt, timeout=timeout)
            text = deepseek_message_text(resp.json())
            if text:
                return text, deepseek_model()
            errors.append("deepseek returned empty content")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"deepseek: {exc}")
    elif os.environ.get("LLM_PROVIDER", "").strip().lower() == "deepseek":
        errors.append("deepseek key missing")

    if gemini_api_keys():
        try:
            resp = post_gemini(
                GEMINI_INTERACTIONS_URL,
                json_body={"model": gemini_model(), "input": prompt},
                timeout=timeout,
            )
            text = gemini_interactions_text(resp.json())
            if text:
                return text, gemini_model()
            errors.append("gemini returned empty content")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"gemini: {exc}")
    else:
        errors.append("gemini key missing")

    raise RuntimeError("LLM completion failed: " + "; ".join(errors))


__all__ = [
    "complete_json_text",
    "gemini_interactions_text",
    "gemini_model",
]
