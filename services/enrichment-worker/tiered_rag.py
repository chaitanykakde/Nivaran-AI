"""Resolved-only, privacy-isolated tiered RAG."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Precedent:
    grievance_id: str
    similarity: float
    tier: str


@dataclass
class RagSnapshot:
    precedents: list[Precedent] = field(default_factory=list)
    context_health: str = "OK"

    @property
    def precedent_ids(self) -> list[str]:
        return [p.grievance_id for p in self.precedents]

    @property
    def precedent_scores(self) -> list[float]:
        return [p.similarity for p in self.precedents]


def to_pgvector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{c:.8f}" for c in vector) + "]"


def _cell(row, key, index):
    if isinstance(row, dict):
        return row[key]
    return row[index]


def retrieve_tiered(
    conn,
    vector: list[float],
    *,
    category_id: str,
    taluka_id: str | None,
    department_id: str,
    complaint_text: str,
    k: int = 5,
    similarity_floor: float | None = None,
    degraded: bool = False,
) -> RagSnapshot:
    """Tier 1 category+taluka, tier 2 category+dept, tier 3 pg_trgm."""
    if similarity_floor is None:
        import os
        default_floor = "0.72" if os.environ.get("EMBEDDING_PROVIDER", "mock") == "gemini" else "0.35"
        similarity_floor = float(os.environ.get("RAG_SIMILARITY_FLOOR", default_floor))
    if degraded or conn is None:
        lexical = _lexical(conn, complaint_text, category_id, k) if conn is not None else []
        health = "DEGRADED_VECTOR" if degraded else ("NOVEL_CASE" if not lexical else "OK")
        return RagSnapshot(precedents=lexical, context_health=health)

    literal = to_pgvector_literal(vector)
    found: list[Precedent] = []
    if taluka_id:
        found.extend(
            _vector_query(
                conn,
                literal,
                """
                SELECT grievance_id, 1 - (embedding <=> %s::vector) AS similarity
                FROM grievances
                WHERE status = 'RESOLVED'
                  AND embedding IS NOT NULL
                  AND sensitive = FALSE
                  AND identity_hiding = FALSE
                  AND category_id = %s
                  AND taluka_id = %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (literal, category_id, taluka_id, literal, k),
                "tier1",
                similarity_floor,
            )
        )
    if len(found) < k:
        found.extend(
            _vector_query(
                conn,
                literal,
                """
                SELECT grievance_id, 1 - (embedding <=> %s::vector) AS similarity
                FROM grievances
                WHERE status = 'RESOLVED'
                  AND embedding IS NOT NULL
                  AND sensitive = FALSE
                  AND identity_hiding = FALSE
                  AND category_id = %s
                  AND responsible_department_id = %s
                  AND grievance_id <> ALL(%s)
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (
                    literal,
                    category_id,
                    department_id,
                    [p.grievance_id for p in found] or [""],
                    literal,
                    k - len(found),
                ),
                "tier2",
                similarity_floor,
            )
        )
    if len(found) < k:
        found.extend(_lexical(conn, complaint_text, category_id, k - len(found), exclude=[p.grievance_id for p in found]))

    if not found:
        return RagSnapshot(precedents=[], context_health="NOVEL_CASE")
    return RagSnapshot(precedents=found[:k], context_health="OK")


def _vector_query(conn, literal, sql, params, tier, floor) -> list[Precedent]:
    rows = conn.execute(sql, params).fetchall()
    out: list[Precedent] = []
    for row in rows:
        sim = float(_cell(row, "similarity", 1))
        if sim >= floor:
            out.append(Precedent(grievance_id=_cell(row, "grievance_id", 0), similarity=sim, tier=tier))
    return out


def _lexical(conn, text: str, category_id: str, k: int, exclude: list[str] | None = None) -> list[Precedent]:
    if not text or k <= 0:
        return []
    exclude = exclude or [""]
    rows = conn.execute(
        """
        SELECT grievance_id, similarity(complaint_text, %s) AS sim
        FROM grievances
        WHERE status = 'RESOLVED'
          AND sensitive = FALSE
          AND identity_hiding = FALSE
          AND category_id = %s
          AND complaint_text IS NOT NULL
          AND grievance_id <> ALL(%s)
        ORDER BY complaint_text <-> %s
        LIMIT %s
        """,
        (text, category_id, exclude, text, k),
    ).fetchall()
    return [
        Precedent(
            grievance_id=_cell(row, "grievance_id", 0),
            similarity=float(_cell(row, "sim", 1) or 0.0),
            tier="tier3",
        )
        for row in rows
        if float(_cell(row, "sim", 1) or 0.0) > 0.05
    ]
