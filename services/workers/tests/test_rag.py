"""RAG precedent ranking (pure) + pgvector literal formatting."""

from __future__ import annotations

from embeddings import MockEmbeddingProvider
from rag import to_pgvector_literal, top_k_precedents

PROVIDER = MockEmbeddingProvider()


def test_pgvector_literal_shape():
    lit = to_pgvector_literal([0.1, -0.2, 0.3])
    assert lit.startswith("[") and lit.endswith("]")
    assert lit.count(",") == 2


def test_top_k_ranks_most_similar_first_and_limits_k():
    query = PROVIDER.embed("water pipeline leak main road")
    candidates = [
        ("H1", PROVIDER.embed("water pipeline leak on main road")),  # very close
        ("H2", PROVIDER.embed("water leak near road")),  # somewhat close
        ("H3", PROVIDER.embed("bribe for ration card")),  # unrelated
        ("H4", PROVIDER.embed("corruption in office")),  # unrelated
    ]
    precedents = top_k_precedents(query, candidates, k=2)
    assert [p.grievance_id for p in precedents] == ["H1", "H2"]
    assert precedents[0].similarity >= precedents[1].similarity


def test_top_k_is_deterministic():
    query = PROVIDER.embed("streetlight outage")
    candidates = [("H1", PROVIDER.embed("streetlight outage"))]
    a = top_k_precedents(query, candidates, k=5)
    b = top_k_precedents(query, candidates, k=5)
    assert a == b
