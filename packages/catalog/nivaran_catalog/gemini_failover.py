"""Gemini API key failover. Tries the next configured key on quota or transport failure."""

from __future__ import annotations

import os
import time
from typing import Any

_LAST_GOOD_INDEX = 0


def gemini_api_keys() -> list[str]:
    """Return unique Gemini keys in priority order. Never log these values."""
    ordered: list[str] = []
    raw_lists = [
        os.environ.get("GEMINI_API_KEYS", ""),
        os.environ.get("GEMINI_API_KEY", ""),
        os.environ.get("GEMINI_API_KEY_BACKUP", ""),
        os.environ.get("GEMINI_API_KEY_2", ""),
        os.environ.get("GOOGLE_API_KEY", ""),
    ]
    for raw in raw_lists:
        for part in raw.split(","):
            key = part.strip()
            if key and key not in ordered:
                ordered.append(key)
    return ordered


def _should_failover(exc: Exception) -> bool:
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status in {401, 403, 408, 409, 429, 500, 502, 503, 504}:
        return True
    text = str(exc).lower()
    return any(
        token in text
        for token in ("429", "quota", "rate", "timeout", "unavailable", "401", "403")
    )


def post_gemini(
    url: str,
    *,
    json_body: dict[str, Any],
    timeout: float,
    extra_headers: dict[str, str] | None = None,
):
    """POST to Gemini, rotating keys when the current key fails or is quota-limited."""
    import httpx

    keys = gemini_api_keys()
    if not keys:
        raise RuntimeError("GEMINI_API_KEY / GEMINI_API_KEYS / GOOGLE_API_KEY is not set")

    global _LAST_GOOD_INDEX
    start = _LAST_GOOD_INDEX % len(keys)
    order = list(range(start, len(keys))) + list(range(start))
    last: Exception | None = None
    deadline = time.monotonic() + timeout
    for idx in order:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        headers = {"x-goog-api-key": keys[idx], "content-type": "application/json"}
        if extra_headers:
            headers.update(extra_headers)
        try:
            resp = httpx.post(url, json=json_body, headers=headers, timeout=remaining)
            resp.raise_for_status()
            _LAST_GOOD_INDEX = idx
            return resp
        except Exception as exc:  # noqa: BLE001 - rotate on quota/auth/transport failure
            from .usage import provider_attempt_failed

            provider_attempt_failed(exc)
            last = exc
            if not _should_failover(exc) and idx == order[-1]:
                break
            continue
    raise RuntimeError(f"Gemini request unavailable ({type(last).__name__ if last else 'budget exhausted'})") from None
