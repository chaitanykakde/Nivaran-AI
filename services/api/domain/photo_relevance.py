"""Reject grievance photos that clearly do not show the reported civic issue.

The check runs only when a Gemini key is configured and the process is not a
pytest run. Tests stay offline. If the model is unavailable or unsure, the photo
is kept so a real report is not blocked.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any

_REJECT_CONFIDENCE = 0.7


def photo_check_enabled() -> bool:
    flag = os.environ.get("PHOTO_RELEVANCE_CHECK", "").strip().lower()
    if flag in {"0", "false", "off", "no"}:
        return False
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    if flag in {"1", "true", "on", "yes"}:
        return True
    from nivaran_catalog.gemini_failover import gemini_api_keys

    return bool(gemini_api_keys())


def mismatch_message(language: str, issue: str, seen: str) -> str:
    issue = (issue or "reported problem").strip()
    seen = (seen or "something else").strip()
    lang = (language or "en").lower()
    if lang.startswith("hi"):
        return (
            f"यह फ़ोटो {seen} दिखाती है, {issue} नहीं। "
            f"कृपया {issue} की साफ़ फ़ोटो अपलोड करें।"
        )
    if lang.startswith("mr"):
        return (
            f"हा फोटो {seen} दाखवतो, {issue} नाही. "
            f"कृपया {issue} चा स्पष्ट फोटो अपलोड करा."
        )
    return (
        f"This photo looks like {seen}, not {issue}. "
        f"Please upload a clear photo of the {issue}."
    )


def _parse_verdict(raw: str) -> dict[str, Any] | None:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _ask_gemini(image: bytes, mime: str, issue: str, summary: str) -> dict[str, Any] | None:
    from nivaran_catalog.gemini_failover import post_gemini
    from nivaran_catalog.llm_complete import gemini_interactions_text, gemini_model

    model = (os.environ.get("GEMINI_VISION_MODEL") or gemini_model()).strip()
    prompt = (
        "You check whether a citizen photo matches a municipal grievance.\n"
        f"Reported issue: {issue}\n"
        f"Complaint summary with personal details already removed: {summary or '(none)'}\n\n"
        "Look at the image and return JSON only with keys: "
        "matches (boolean), seen (short English description of what the photo shows), "
        "confidence (0 to 1).\n"
        "Set matches to false only when the photo clearly does not show the reported issue. "
        "A cloud, a selfie, food, a screenshot, or an unrelated scene does not match a water leak, "
        "road damage, garbage, or streetlight complaint. "
        "If the photo is blurry but could still show the issue, set matches to true. "
        "If you are unsure, set matches to true. "
        "Do not include names, phone numbers, or addresses."
    )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )
    body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime,
                            "data": base64.b64encode(image).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    resp = post_gemini(url, json_body=body, timeout=20.0)
    return _parse_verdict(gemini_interactions_text(resp.json()))


def rejection_for_photo(
    *,
    image: bytes,
    mime: str,
    category_label: str | None,
    scrubbed_summary: str | None,
    language: str,
) -> str | None:
    """Return a citizen message when the photo clearly mismatches, else None."""
    if not photo_check_enabled():
        return None
    issue = (category_label or "").strip() or "reported problem"
    summary = (scrubbed_summary or "").strip()[:400]
    try:
        verdict = _ask_gemini(image, mime, issue, summary)
    except Exception:
        return None
    if not verdict:
        return None
    matches = verdict.get("matches")
    try:
        confidence = float(verdict.get("confidence") or 0)
    except (TypeError, ValueError):
        confidence = 0.0
    if matches is False and confidence >= _REJECT_CONFIDENCE:
        seen = str(verdict.get("seen") or "something unrelated")
        return mismatch_message(language, issue, seen)
    return None
