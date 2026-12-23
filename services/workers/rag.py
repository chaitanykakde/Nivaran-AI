"""RAG / precedent lookup.

Embeds a confirmed grievance into ``grievances.embedding`` and retrieves the
top-k nearest historical precedents (from ``grievance_history``) via pgvector
cosine distance (``<=>``), returning their ``grievance_id`` values as supporting
evidence for triage.

Two layers:
  * :func:`top_k_precedents` — pure Python over in-memory (id, vector) pairs,
    unit-testable with no DB.
  * :func:`backfill_and_retrieve` — DB-backed: writes the embedding, runs the
    pgvector query. Skips gracefully (returns ``[]``) when the DB is absent or
    no history embeddings are populated yet.
"""

from __future__ import annotations

from dataclasses import dataclass

from clustering import cosine_similarity
from embeddings import EmbeddingProvider


@dataclass(frozen=True)
class Precedent:
    grievance_id: str
    similarity: float


def to_pgvector_literal(vector: list[float]) -> str:
    """Render a float list as a pgvector text literal: ``[v1,v2,...]``."""
    return "[" + ",".join(f"{component:.8f}" for component in vector) + "]"


def top_k_precedents(
    query_vector: list[float],
    candidates: list[tuple[str, list[float]]],
    *,
    k: int = 5,
) -> list[Precedent]:
    """Rank ``candidates`` (id, vector) by cosine similarity to the query."""
    scored = [
        Precedent(grievance_id=gid, similarity=cosine_similarity(query_vector, vec))
        for gid, vec in candidates
    ]
    scored.sort(key=lambda p: (-p.similarity, p.grievance_id))
    return scored[:k]


def embed_grievance(
    provider: EmbeddingProvider, *, scrubbed_summary: str
) -> list[float]:
    """Compute the grievance embedding from its scrubbed summary (no PII)."""
    return provider.embed(scrubbed_summary)


def store_embedding(conn, grievance_id: str, vector: list[float]) -> bool:
    """Persist the embedding onto the #GRV row. DB-gated -> ``False`` if no conn."""
    if conn is None:
        return False
    conn.execute(
        "UPDATE grievances SET embedding = %s::vector WHERE grievance_id = %s",
        (to_pgvector_literal(vector), grievance_id),
    )
    return True


def retrieve_precedents(conn, vector: list[float], *, k: int = 5) -> list[Precedent]:
    """Query ``grievance_history`` for the k nearest precedents via pgvector.

    Returns ``[]`` when there is no DB or no populated history embeddings.
    ``1 - (embedding <=> q)`` converts cosine distance back to similarity.
    """
    if conn is None:
        return []
    literal = to_pgvector_literal(vector)
    rows = conn.execute(
        """
        SELECT grievance_id, 1 - (embedding <=> %s::vector) AS similarity
        FROM grievance_history
        WHERE embedding IS NOT NULL
        ORDER BY embedding <=> %s::vector
        LIMIT %s
        """,
        (literal, literal, k),
    ).fetchall()
    return [Precedent(grievance_id=row[0], similarity=float(row[1])) for row in rows]


def backfill_and_retrieve(
    conn,
    provider: EmbeddingProvider,
    *,
    grievance_id: str,
    scrubbed_summary: str,
    k: int = 5,
) -> tuple[list[float], list[Precedent]]:
    """Embed + store the grievance vector, then fetch its precedents."""
    vector = embed_grievance(provider, scrubbed_summary=scrubbed_summary)
    store_embedding(conn, grievance_id, vector)
    precedents = retrieve_precedents(conn, vector, k=k)
    return vector, precedents


__all__ = [
    "Precedent",
    "to_pgvector_literal",
    "top_k_precedents",
    "embed_grievance",
    "store_embedding",
    "retrieve_precedents",
    "backfill_and_retrieve",
]
