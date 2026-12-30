"""Resolved/closed, privacy-isolated tiered RAG with an honest quality floor."""

from __future__ import annotations

from dataclasses import dataclass, field

VECTOR_OK_FLOOR = 0.72
LEXICAL_OK_FLOOR = 0.45


@dataclass(frozen=True)
class Precedent:
    grievance_id: str
    similarity: float
    tier: str
    dedupe_key: str | None = None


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


def _dedupe_precedents(items: list[Precedent], k: int) -> list[Precedent]:
    """Prefer distinct historical complaint/resolution texts before falling back to duplicates."""
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    unique: list[Precedent] = []
    dupes: list[Precedent] = []
    for p in items:
        if p.grievance_id in seen_ids:
            continue
        seen_ids.add(p.grievance_id)
        if p.dedupe_key and p.dedupe_key in seen_keys:
            dupes.append(p)
        else:
            if p.dedupe_key:
                seen_keys.add(p.dedupe_key)
            unique.append(p)
    return (unique + dupes)[:k]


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
    exclude_grievance_id: str | None = None,
) -> RagSnapshot:
    """Tier 1 category+taluka, tier 2 category+dept, tier 3 pg_trgm."""
    if similarity_floor is None:
        import os
        default_floor = "0.72" if os.environ.get("EMBEDDING_PROVIDER", "mock") == "gemini" else "0.35"
        similarity_floor = float(os.environ.get("RAG_SIMILARITY_FLOOR", default_floor))
    base_exclude = [exclude_grievance_id] if exclude_grievance_id else [""]
    fetch_k = max(k * 3, k)
    if degraded or conn is None:
        lexical = _lexical(conn, complaint_text, category_id, fetch_k, exclude=base_exclude) if conn is not None else []
        picked = _dedupe_precedents(lexical, k)
        health = "DEGRADED_VECTOR" if degraded else _health_for(picked, vector_used=False)
        return RagSnapshot(precedents=picked, context_health=health)

    literal = to_pgvector_literal(vector)
    found: list[Precedent] = []
    if taluka_id and taluka_id != "UNMAPPED":
        found.extend(
            _vector_query(
                conn,
                literal,
                """
                SELECT grievance_id, 1 - (embedding <=> %s::vector) AS similarity,
                       COALESCE(complaint_text, '') AS complaint_text,
                       COALESCE(resolution_text, '') AS resolution_text
                FROM grievances
                WHERE status IN ('RESOLVED', 'CLOSED')
                  AND embedding IS NOT NULL
                  AND category_id NOT IN (SELECT category_id FROM category_master WHERE sensitive OR identity_hiding)
                  AND sensitive = FALSE
                  AND identity_hiding = FALSE
                  AND precedent_excluded = FALSE
                  AND category_id = %s
                  AND taluka_id = %s
                  AND grievance_id <> ALL(%s)
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (literal, category_id, taluka_id, base_exclude, literal, fetch_k),
                "tier1",
                similarity_floor,
            )
        )
    distinct_so_far = _dedupe_precedents([p for p in found if _passes_floor(p)], k)
    if len(distinct_so_far) < k:
        exclude_ids = list(dict.fromkeys([*base_exclude, *(p.grievance_id for p in found)]))
        found.extend(
            _vector_query(
                conn,
                literal,
                """
                SELECT grievance_id, 1 - (embedding <=> %s::vector) AS similarity,
                       COALESCE(complaint_text, '') AS complaint_text,
                       COALESCE(resolution_text, '') AS resolution_text
                FROM grievances
                WHERE status IN ('RESOLVED', 'CLOSED')
                  AND embedding IS NOT NULL
                  AND category_id NOT IN (SELECT category_id FROM category_master WHERE sensitive OR identity_hiding)
                  AND sensitive = FALSE
                  AND identity_hiding = FALSE
                  AND precedent_excluded = FALSE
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
                    exclude_ids,
                    literal,
                    fetch_k,
                ),
                "tier2",
                similarity_floor,
            )
        )
    distinct_so_far = _dedupe_precedents([p for p in found if _passes_floor(p)], k)
    if len(distinct_so_far) < k:
        exclude_ids = list(dict.fromkeys([*base_exclude, *(p.grievance_id for p in found)]))
        found.extend(_lexical(conn, complaint_text, category_id, fetch_k, exclude=exclude_ids))

    kept = _dedupe_precedents([p for p in found if _passes_floor(p)], k)
    if not kept:
        return RagSnapshot(precedents=[], context_health="NOVEL_CASE")
    return RagSnapshot(precedents=kept, context_health=_health_for(kept, vector_used=True))


def _passes_floor(precedent: Precedent) -> bool:
    if precedent.tier == "tier3":
        return precedent.similarity >= LEXICAL_OK_FLOOR
    return precedent.similarity >= VECTOR_OK_FLOOR


def _health_for(precedents: list[Precedent], *, vector_used: bool) -> str:
    if not precedents:
        return "NOVEL_CASE"
    if any(_passes_floor(p) for p in precedents):
        return "OK"
    return "NOVEL_CASE"


def _row_dedupe_key(row) -> str | None:
    try:
        ct = str(_cell(row, "complaint_text", 2) or "").strip().lower()
        rt = str(_cell(row, "resolution_text", 3) or "").strip().lower()
    except (KeyError, IndexError):
        return None
    if not ct and not rt:
        return None
    return f"{' '.join(ct.split())}|{' '.join(rt.split())}"


def _vector_query(conn, literal, sql, params, tier, floor) -> list[Precedent]:
    rows = conn.execute(sql, params).fetchall()
    out: list[Precedent] = []
    for row in rows:
        sim = float(_cell(row, "similarity", 1))
        if sim >= floor:
            out.append(
                Precedent(
                    grievance_id=_cell(row, "grievance_id", 0),
                    similarity=sim,
                    tier=tier,
                    dedupe_key=_row_dedupe_key(row),
                )
            )
    return out


def _lexical(conn, text: str, category_id: str, k: int, exclude: list[str] | None = None) -> list[Precedent]:
    if not text or k <= 0:
        return []
    exclude = exclude or [""]
    rows = conn.execute(
        """
        SELECT grievance_id, similarity(complaint_text, %s) AS sim,
               COALESCE(complaint_text, '') AS complaint_text,
               COALESCE(resolution_text, '') AS resolution_text
        FROM grievances
        WHERE status IN ('RESOLVED', 'CLOSED')
          AND category_id NOT IN (SELECT category_id FROM category_master WHERE sensitive OR identity_hiding)
                  AND sensitive = FALSE
          AND identity_hiding = FALSE
          AND precedent_excluded = FALSE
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
            dedupe_key=_row_dedupe_key(row),
        )
        for row in rows
        if float(_cell(row, "sim", 1) or 0.0) >= LEXICAL_OK_FLOOR
    ]
