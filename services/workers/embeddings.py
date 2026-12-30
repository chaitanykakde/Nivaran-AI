"""Pluggable embedding providers producing fixed-width (1536-dim) vectors.

``EMBEDDING_PROVIDER`` selects the implementation (default ``mock``):

* ``mock``   — fully DETERMINISTIC, offline, no network. Uses signed feature
  hashing (the hashing trick) over word tokens so that semantically overlapping
  text yields vectors with high cosine similarity. This is what makes the
  clustering / RAG tests reproducible without any model or API key.
* ``gemini`` — real neural provider via ``gemini-embedding-001``. Production
  must use this path; hashing is refused when ``EMBEDDING_REQUIRE_NEURAL=1``.

Embeddings are the ONLY place vectors are produced in the system.
"""

from __future__ import annotations

import hashlib
import math
import os
import random
import re
import time
from typing import Protocol

DEFAULT_DIM = 1536

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingProvider(Protocol):
    """Anything that turns text into a fixed-length float vector."""

    dim: int

    def embed(self, text: str) -> list[float]: ...


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


def _bucket(token: str, dim: int) -> tuple[int, float]:
    """Map a token to a (index, sign) pair via a stable blake2b digest."""
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    index = value % dim
    sign = 1.0 if (value >> 63) & 1 else -1.0
    return index, sign


class MockEmbeddingProvider:
    """Deterministic, dependency-free embeddings via signed feature hashing.

    Properties relied on by tests:
      * Same input -> identical output (pure function of the text).
      * Output length == ``dim`` (1536 to match the pgvector schema).
      * L2-normalized, so dot product == cosine similarity.
      * Word overlap -> higher cosine similarity (near-duplicate detection).
    """

    def __init__(self, dim: int = DEFAULT_DIM) -> None:
        self.dim = dim
        self.model = "mock-hashing"

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = _tokenize(text)
        if not tokens:
            # Deterministic, non-zero unit vector for empty text so cosine math
            # never divides by zero.
            vec[0] = 1.0
            return vec
        for token in tokens:
            index, sign = _bucket(token, self.dim)
            vec[index] += sign
        norm = math.sqrt(sum(component * component for component in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return [component / norm for component in vec]


EMBED_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:embedContent"


class GeminiEmbeddingProvider:
    """Real neural provider via Google ``embedContent`` (for an embedding-capable key).

    Production uses this adapter. Timeouts fail the embed call so Component 2
    can mark ``DEGRADED_VECTOR`` instead of silently hashing.
    """

    def __init__(self, dim: int = DEFAULT_DIM, model: str | None = None,
                 timeout: float | None = None, max_retries: int | None = None) -> None:
        self.dim = dim
        self.model = model or os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-001")
        self.timeout = float(timeout if timeout is not None else os.environ.get("EMBEDDING_TIMEOUT_SECONDS", "8"))
        self.max_retries = int(
            max_retries if max_retries is not None else os.environ.get("EMBEDDING_MAX_RETRIES", "5")
        )
        self.retry_base = float(os.environ.get("EMBEDDING_RETRY_BASE_SECONDS", "0.4"))

    def embed(self, text: str) -> list[float]:
        from nivaran_catalog.gemini_failover import gemini_api_keys, post_gemini

        if not gemini_api_keys():
            raise RuntimeError("GEMINI_API_KEY/GOOGLE_API_KEY not set for gemini embeddings")
        url = EMBED_ENDPOINT.format(model=self.model)
        body = {
            "model": f"models/{self.model}",
            "content": {"parts": [{"text": text or ""}]},
            "outputDimensionality": self.dim,
        }
        from nivaran_catalog.usage import error_status, observe_provider

        def count_tokens():
            # embedContent reports no usage, so ask Gemini's free token counter.
            return post_gemini(url.replace(":embedContent", ":countTokens"), timeout=2,
                               json_body={"contents": [body["content"]]}).json().get("totalTokens")

        last: Exception | None = None
        retried_429 = False
        for attempt in range(self.max_retries + 1):
            try:
                resp = observe_provider("EMBEDDING", "gemini", self.model, lambda: post_gemini(
                    url, json_body=body, timeout=self.timeout,
                ), recovered_429=retried_429, count_prompt=count_tokens)
                values = resp.json()["embedding"]["values"]
                # Fit to the pgvector column width, then L2-normalize.
                vec = (list(values) + [0.0] * self.dim)[: self.dim]
                norm = sum(v * v for v in vec) ** 0.5 or 1.0
                return [v / norm for v in vec]
            except Exception as exc:  # noqa: BLE001 - retry transient, surface the rest
                last = exc
                retried_429 |= error_status(exc) == "RATE_LIMITED_429"
                if attempt >= self.max_retries or not _retryable_embed_error(exc):
                    break
                delay = self.retry_base * (2 ** attempt)
                jitter = random.uniform(0, delay * 0.25)
                time.sleep(delay + jitter)
        raise RuntimeError(
            f"Gemini embeddings unavailable for this key/model ({self.model}): {last}."
        )


def _retryable_embed_error(exc: Exception) -> bool:
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status in {408, 409, 429, 500, 502, 503, 504}:
        return True
    text = str(exc).lower()
    return any(token in text for token in ("429", "quota", "rate", "timeout", "unavailable", "temporar"))


def neural_required() -> bool:
    return os.environ.get("EMBEDDING_REQUIRE_NEURAL", "0") == "1"


def get_embedding_provider(
    name: str | None = None, dim: int = DEFAULT_DIM
) -> EmbeddingProvider:
    """Factory honoring ``EMBEDDING_PROVIDER`` (default ``mock``).

    ``mock`` / ``hashing`` -> deterministic feature-hashing (offline tests).
    ``gemini`` -> real neural embeddings via embedContent.
    Production sets ``EMBEDDING_REQUIRE_NEURAL=1`` and refuses hashing.
    """
    name = (name or os.environ.get("EMBEDDING_PROVIDER", "mock")).strip().lower()
    if name in ("mock", "hashing"):
        if neural_required():
            raise RuntimeError("neural embeddings required; hashing fallback is disabled")
        return MockEmbeddingProvider(dim=dim)
    if name == "gemini":
        return GeminiEmbeddingProvider(dim=dim)
    raise ValueError(f"unknown EMBEDDING_PROVIDER: {name!r}")


__all__ = [
    "DEFAULT_DIM",
    "EmbeddingProvider",
    "MockEmbeddingProvider",
    "GeminiEmbeddingProvider",
    "get_embedding_provider",
]
