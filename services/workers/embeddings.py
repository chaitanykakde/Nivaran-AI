"""Pluggable embedding providers producing fixed-width (1536-dim) vectors.

``EMBEDDING_PROVIDER`` selects the implementation (default ``mock``):

* ``mock``   — fully DETERMINISTIC, offline, no network. Uses signed feature
  hashing (the hashing trick) over word tokens so that semantically overlapping
  text yields vectors with high cosine similarity. This is what makes the
  clustering / RAG tests reproducible without any model or API key.
* ``gemini`` — real provider placeholder. Intentionally raises
  ``NotImplementedError`` until wired to the Gemini embeddings endpoint; the
  worker only computes vectors here (never during Part 1 intake).

Embeddings are the ONLY place vectors are produced in the system.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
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


class GeminiEmbeddingProvider:
    """Real provider stub. Vectors are computed only in this worker step."""

    def __init__(self, dim: int = DEFAULT_DIM) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:  # pragma: no cover - not offline
        raise NotImplementedError(
            "Gemini embedding provider is not wired yet; set EMBEDDING_PROVIDER=mock "
            "for offline/deterministic runs."
        )


def get_embedding_provider(
    name: str | None = None, dim: int = DEFAULT_DIM
) -> EmbeddingProvider:
    """Factory honoring ``EMBEDDING_PROVIDER`` (default ``mock``)."""
    name = (name or os.environ.get("EMBEDDING_PROVIDER", "mock")).strip().lower()
    if name == "mock":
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
