"""Provider-agnostic LLM adapter.

LLM_PROVIDER = gemini | openai_compat | mock
  - gemini (default in cloud/integration): Google Generative Language REST API,
    strict JSON mode, validated into LLMExtraction, with timeout + one retry.
  - mock: deterministic, offline, catalog-grounded keyword matcher for unit tests.
  - openai_compat: thin OpenAI-compatible chat/JSON adapter (optional).

No raw audio, no embeddings. Only scrubbed text + a compact catalog projection
are ever sent to the model.
"""

from __future__ import annotations

import json
import os
from typing import Any

from schemas import LLMExtraction

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


def _loads_lenient(text: str) -> dict:
    """Parse JSON that may be wrapped in ```json fences or prose."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("```")[1] if "```" in t[3:] else t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
    i, j = t.find("{"), t.rfind("}")
    if i != -1 and j != -1 and j > i:
        t = t[i : j + 1]
    return json.loads(t)


def _build_prompt(scrubbed_text: str, projection: dict[str, Any]) -> str:
    cats = "\n".join(
        f"  {c['category_id']}: {c['label']}"
        + (" [SENSITIVE]" if c.get("sensitive") or c.get("identity_hiding") else "")
        for c in projection.get("categories", [])
    )
    talukas = ", ".join(projection.get("talukas", [])) or "(none)"
    return (
        "You are a municipal grievance intake classifier. Choose the single best "
        "category for the citizen complaint STRICTLY from the catalog below. Use ONLY "
        "a category_id that appears in the list. If a taluka is clearly mentioned, pick "
        "it ONLY from the taluka list; otherwise return null.\n\n"
        f"CATEGORIES:\n{cats}\n\nTALUKAS: {talukas}\n\n"
        f"COMPLAINT (PII already redacted):\n\"\"\"\n{scrubbed_text}\n\"\"\"\n\n"
        "Return JSON only with keys: category_id (string from the list), "
        "broad_location_taluka (string from taluka list or null), "
        "broad_location_locality (string or null), urgency (LOW|MEDIUM|HIGH|CRITICAL), "
        "confidence (0..1 float, your calibrated certainty), reasoning (one short "
        "PII-free sentence)."
    )


class LLMClient:
    def extract(self, scrubbed_text: str, projection: dict[str, Any]) -> LLMExtraction:
        raise NotImplementedError


class GeminiClient(LLMClient):
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 20.0,
        max_retries: int = 1,
    ) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY / GOOGLE_API_KEY is not set")
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self.timeout = timeout
        self.max_retries = max_retries

    def _call(self, prompt: str) -> str:
        """Call the Gemini Interactions API and return the model's text output."""
        import httpx

        body = {"model": self.model, "input": prompt}
        headers = {"x-goog-api-key": self.api_key, "content-type": "application/json"}
        resp = httpx.post(GEMINI_ENDPOINT, json=body, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        texts: list[str] = []
        for step in data.get("steps", []):
            if step.get("type") == "model_output":
                for part in step.get("content", []):
                    if part.get("type") == "text" and part.get("text"):
                        texts.append(part["text"])
        return "".join(texts).strip()

    def extract(self, scrubbed_text: str, projection: dict[str, Any]) -> LLMExtraction:
        prompt = _build_prompt(scrubbed_text, projection)
        last_err: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                raw = self._call(prompt)
                return LLMExtraction.model_validate(_loads_lenient(raw))
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        # Deterministic low-confidence fallback keeps the graph alive on LLM failure.
        raise LLMError(f"Gemini extraction failed: {last_err}")


class MockLLMClient(LLMClient):
    """Offline, deterministic, catalog-grounded keyword matcher (unit tests)."""

    def extract(self, scrubbed_text: str, projection: dict[str, Any]) -> LLMExtraction:
        text = (scrubbed_text or "").lower()
        best_id: str | None = None
        best_score = 0
        for cat in projection.get("categories", []):
            label_words = {w for w in cat["label"].lower().replace("/", " ").split() if len(w) > 3}
            score = sum(1 for w in label_words if w in text)
            if score > best_score:
                best_score, best_id = score, cat["category_id"]
        taluka = None
        for t in projection.get("talukas", []):
            if t.lower() in text:
                taluka = t
                break
        if best_id is None:
            # Nothing matched -> lowest category in list or a safe default id.
            cats = projection.get("categories", [])
            best_id = cats[-1]["category_id"] if cats else "C030"
            confidence = 0.4
        else:
            confidence = min(0.95, 0.6 + 0.15 * best_score)
        urgency = "HIGH" if any(w in text for w in ("urgent", "danger", "fire", "flood")) else "MEDIUM"
        return LLMExtraction(
            category_id=best_id,
            broad_location_taluka=taluka,
            urgency=urgency,
            confidence=confidence,
            reasoning="mock keyword match",
        )


class LLMError(RuntimeError):
    pass


def build_llm_client(provider: str | None = None) -> LLMClient:
    provider = (provider or os.environ.get("LLM_PROVIDER", "mock")).lower()
    if provider == "gemini":
        return GeminiClient()
    if provider in ("mock", "offline", ""):
        return MockLLMClient()
    if provider == "openai_compat":
        raise NotImplementedError("openai_compat provider is a stub for Part 1")
    raise ValueError(f"unknown LLM_PROVIDER: {provider}")


__all__ = ["LLMClient", "GeminiClient", "MockLLMClient", "LLMError", "build_llm_client"]
