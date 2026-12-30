"""Provider-agnostic LLM adapter.

LLM_PROVIDER = deepseek | gemini | openai_compat | mock
  - deepseek (cloud/integration default): DeepSeek Chat Completions, JSON mode,
    with Gemini as fallback when DeepSeek is missing or fails.
  - gemini: Google Generative Language REST API only.
  - mock: deterministic, offline, catalog-grounded keyword matcher for unit tests.
  - openai_compat: alias for the DeepSeek OpenAI-compatible adapter.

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
DEFAULT_DEEPSEEK_MODEL = "deepseek-ai/deepseek-v4.1-flash-1214"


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
        from nivaran_catalog.gemini_failover import gemini_api_keys

        keys = [api_key] if api_key else gemini_api_keys()
        if not keys:
            raise RuntimeError("GEMINI_API_KEY / GOOGLE_API_KEY is not set")
        self.api_key = keys[0]
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self.timeout = timeout
        self.max_retries = max_retries

    def _call(self, prompt: str) -> str:
        """Call the Gemini Interactions API and return the model's text output."""
        from nivaran_catalog.gemini_failover import post_gemini
        from nivaran_catalog.llm_complete import gemini_interactions_text
        from nivaran_catalog.usage import observe_provider

        body = {"model": self.model, "input": prompt}
        resp = observe_provider("INTAKE", "gemini", self.model, lambda: post_gemini(
            GEMINI_ENDPOINT, json_body=body, timeout=self.timeout))
        resp.raise_for_status()
        return gemini_interactions_text(resp.json())

    def extract(self, scrubbed_text: str, projection: dict[str, Any]) -> LLMExtraction:
        prompt = _build_prompt(scrubbed_text, projection)
        last_err: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                raw = self._call(prompt)
                return LLMExtraction.model_validate(_loads_lenient(raw))
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        raise LLMError(f"Gemini extraction failed: {last_err}")


class DeepSeekClient(LLMClient):
    def __init__(
        self,
        model: str | None = None,
        timeout: float = 20.0,
        max_retries: int = 1,
    ) -> None:
        from nivaran_catalog.deepseek_client import deepseek_api_keys, deepseek_model

        if not deepseek_api_keys():
            raise RuntimeError("DEEPSEEK_API_KEY / DEEPSEEK_API_KEYS is not set")
        self.model = model or deepseek_model()
        self.timeout = timeout
        self.max_retries = max_retries

    def _call(self, prompt: str) -> str:
        from nivaran_catalog.deepseek_client import deepseek_message_text, post_deepseek_chat
        from nivaran_catalog.usage import observe_provider

        resp = observe_provider("INTAKE", "deepseek", self.model, lambda: post_deepseek_chat(
            prompt, timeout=self.timeout, model=self.model))
        return deepseek_message_text(resp.json())

    def extract(self, scrubbed_text: str, projection: dict[str, Any]) -> LLMExtraction:
        prompt = _build_prompt(scrubbed_text, projection)
        last_err: Exception | None = None
        for _ in range(self.max_retries + 1):
            try:
                raw = self._call(prompt)
                return LLMExtraction.model_validate(_loads_lenient(raw))
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        raise LLMError(f"DeepSeek extraction failed: {last_err}")


class FallbackLLMClient(LLMClient):
    """DeepSeek primary, Gemini fallback. Records the model that actually answered."""

    def __init__(
        self,
        timeout: float = 20.0,
        max_retries: int = 1,
    ) -> None:
        from nivaran_catalog.deepseek_client import deepseek_api_keys, deepseek_model
        from nivaran_catalog.gemini_failover import gemini_api_keys

        if not deepseek_api_keys() and not gemini_api_keys():
            raise RuntimeError(
                "DEEPSEEK_API_KEY is not set and GEMINI_API_KEY / GOOGLE_API_KEY is not set"
            )
        self.timeout = timeout
        self.max_retries = max_retries
        self.model = deepseek_model() if deepseek_api_keys() else (
            os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        )
        self._deepseek = DeepSeekClient(timeout=timeout, max_retries=max_retries) if deepseek_api_keys() else None
        self._gemini = GeminiClient(timeout=timeout, max_retries=max_retries) if gemini_api_keys() else None

    def extract(self, scrubbed_text: str, projection: dict[str, Any]) -> LLMExtraction:
        last_err: Exception | None = None
        if self._deepseek is not None:
            try:
                result = self._deepseek.extract(scrubbed_text, projection)
                self.model = self._deepseek.model
                return result
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        if self._gemini is not None:
            try:
                result = self._gemini.extract(scrubbed_text, projection)
                self.model = self._gemini.model
                return result
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        raise LLMError(f"DeepSeek primary and Gemini fallback failed: {last_err}")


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
    if provider in ("deepseek", "openai_compat"):
        return FallbackLLMClient()
    if provider == "gemini":
        return GeminiClient()
    if provider in ("mock", "offline", ""):
        return MockLLMClient()
    raise ValueError(f"unknown LLM_PROVIDER: {provider}")


__all__ = [
    "LLMClient",
    "GeminiClient",
    "DeepSeekClient",
    "FallbackLLMClient",
    "MockLLMClient",
    "LLMError",
    "build_llm_client",
]
