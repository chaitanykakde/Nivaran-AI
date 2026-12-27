"""Mock embedding provider: 1536-dim, deterministic, similarity-preserving."""

from __future__ import annotations

from clustering import cosine_similarity
from embeddings import DEFAULT_DIM, MockEmbeddingProvider, get_embedding_provider


def test_mock_vectors_are_1536_dim():
    provider = MockEmbeddingProvider()
    vec = provider.embed("water supply broken in ward 4")
    assert len(vec) == DEFAULT_DIM == 1536


def test_mock_is_deterministic():
    provider = MockEmbeddingProvider()
    a = provider.embed("streetlight not working near market")
    b = provider.embed("streetlight not working near market")
    assert a == b


def test_mock_vectors_are_unit_normalized():
    provider = MockEmbeddingProvider()
    vec = provider.embed("garbage not collected for a week")
    norm = sum(x * x for x in vec) ** 0.5
    assert abs(norm - 1.0) < 1e-9


def test_word_overlap_yields_higher_similarity():
    provider = MockEmbeddingProvider()
    base = provider.embed("water pipeline leak near main road")
    near = provider.embed("water pipeline leak on the main road")
    far = provider.embed("corruption bribe demanded by clerk")
    assert cosine_similarity(base, near) > cosine_similarity(base, far)


def test_empty_text_is_safe_unit_vector():
    provider = MockEmbeddingProvider()
    vec = provider.embed("")
    assert len(vec) == 1536
    assert abs(sum(x * x for x in vec) ** 0.5 - 1.0) < 1e-9


def test_factory_default_is_mock():
    provider = get_embedding_provider()
    assert isinstance(provider, MockEmbeddingProvider)


def test_neural_required_refuses_hashing(monkeypatch):
    monkeypatch.setenv("EMBEDDING_REQUIRE_NEURAL", "1")
    try:
        get_embedding_provider("mock")
        raise AssertionError("hashing must be refused when neural is required")
    except RuntimeError as exc:
        assert "hashing fallback is disabled" in str(exc)
