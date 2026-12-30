"""Gemini transport used exclusively by official notice collection."""
from dataclasses import dataclass
import os

import httpx
from nivaran_catalog.usage import observe_provider


DEFAULT_MODEL = "gemini-3.8-flash"
API = "https://generativelanguage.googleapis.com/v1beta/interactions"


class GeminiError(RuntimeError):
    """An upstream failure that carries no credentials or document contents."""


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    output_tokens: int


def generate(prompt, schema, *, model):
    key = os.getenv("NIVARAN_NOTICE_GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not key:
        raise GeminiError("A Gemini API key is required for official notice collection")
    payload = {
        "model": model,
        "input": prompt,
        "tools": [{"type": "google_search"}, {"type": "url_context"}],
        "store": False,
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": schema.model_json_schema(),
        },
    }
    try:
        response = observe_provider("NOTICE_COLLECTOR", "gemini", model, lambda: httpx.post(
            API, json=payload, headers={"x-goog-api-key": key, "Api-Revision": "2026-05-20"},
            timeout=httpx.Timeout(float(os.getenv("NIVARAN_NOTICE_TIMEOUT_S", "90")), connect=10),
        ))
    except httpx.HTTPError as exc:
        raise GeminiError(f"Gemini request failed ({type(exc).__name__})") from None
    if not response.is_success:
        raise GeminiError(f"Gemini returned HTTP {response.status_code}")
    data = response.json()
    outputs = data.get("steps") or data.get("outputs") or []
    from research import canonical_url

    blocks = [
        part for step in outputs if step.get("type") in {"model_output", "text"}
        for part in (step.get("content") or [step]) if part.get("type") == "text"
    ]
    citations = {
        canonical_url(annotation["url"])
        for part in blocks for annotation in part.get("annotations", [])
        if annotation.get("type") == "url_citation" and annotation.get("url")
    }
    for step in outputs:
        if step.get("type") != "url_context_result":
            continue
        entries = step.get("result") or step.get("results") or []
        if isinstance(entries, dict):
            entries = entries.get("urls") or entries.get("url_metadata") or []
        for entry in entries:
            url = entry.get("url") or entry.get("retrieved_url")
            if url and entry.get("status") in {"success", "ok"}:
                citations.add(canonical_url(url))
    text = "".join(part.get("text", "") for part in blocks)
    if not text:
        raise GeminiError("Gemini returned no structured answer")
    usage = data.get("usage") or {}
    return schema.model_validate_json(text), Usage(
        data.get("model") or model,
        usage.get("total_input_tokens") or usage.get("input_tokens") or 0,
        usage.get("total_output_tokens") or usage.get("output_tokens") or 0,
    ), citations
