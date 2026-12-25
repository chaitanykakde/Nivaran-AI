"""Idempotent embedding backfill for RAG precedent matching.

Populates ``grievance_history.embedding`` (from ``complaint_text``) and any
``grievances.embedding`` rows that are still NULL (from ``scrubbed_summary``),
so the worker's RAG lookup returns real top-k precedents instead of [].

Resume-safe: only touches rows WHERE embedding IS NULL, so re-running continues.
Batched + retry-aware. Uses EMBEDDING_PROVIDER (default mock = deterministic
feature-hashing; must match the live worker's provider for a shared vector space).

Usage:
  DATABASE_URL=... EMBEDDING_PROVIDER=hashing python services/workers/backfill_embeddings.py
  options: --batch-size N  --tables grievance_history,grievances  --sleep 0.0  --dry-run
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import psycopg

_ROOT = Path(__file__).resolve().parents[2]
for extra in (_ROOT / "packages" / "catalog", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from embeddings import get_embedding_provider
from rag import to_pgvector_literal

TABLES = {
    "grievance_history": ("grievance_id", "complaint_text"),
    "grievances": ("grievance_id", "COALESCE(complaint_text, scrubbed_summary, '')"),
}


def _dsn() -> str:
    dsn = os.environ.get("DATABASE_URL") or os.environ.get("CATALOG_DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL is required")
    return dsn.replace("postgresql+psycopg://", "postgresql://")


def _null_count(conn, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {table} WHERE embedding IS NULL").fetchone()[0]


def backfill_table(conn, table: str, provider, *, batch_size: int, sleep: float, dry_run: bool, force: bool = False) -> int:
    id_col, text_expr = TABLES[table]
    total = 0
    before = _null_count(conn, table)
    print(f"[{table}] embedding IS NULL before: {before} force={force}")
    offset = 0
    while True:
        if force:
            rows = conn.execute(
                f"SELECT {id_col}, {text_expr} FROM {table} ORDER BY {id_col} OFFSET %s LIMIT %s",
                (offset, batch_size),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {id_col}, {text_expr} FROM {table} WHERE embedding IS NULL LIMIT %s",
                (batch_size,),
            ).fetchall()
        if not rows:
            break
        for row_id, text in rows:
            vec = provider.embed(text or "")
            if not dry_run:
                if table == "grievances":
                    conn.execute(
                        """
                        UPDATE grievances
                        SET embedding = %s::vector,
                            embedding_model = %s,
                            embedding_version = %s,
                            content_hash = %s
                        WHERE grievance_id = %s
                        """,
                        (
                            to_pgvector_literal(vec),
                            getattr(provider, "model", "unknown"),
                            os.environ.get("EMBEDDING_VERSION", "gemini-embedding-001-v1"),
                            __import__("hashlib").sha256((text or "").encode("utf-8")).hexdigest(),
                            row_id,
                        ),
                    )
                else:
                    conn.execute(
                        f"UPDATE {table} SET embedding = %s::vector WHERE {id_col} = %s",
                        (to_pgvector_literal(vec), row_id),
                    )
            total += 1
            if sleep:
                time.sleep(sleep)
        if dry_run:
            print(f"[{table}] dry-run embedded {len(rows)} (not written); stopping")
            break
        conn.commit()
        print(f"[{table}] committed batch; done so far: {total}")
        if force:
            offset += len(rows)
            if len(rows) < batch_size:
                break
    after = _null_count(conn, table)
    print(f"[{table}] embedding IS NULL after: {after} | updated: {total}")
    return total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-size", type=int, default=200)
    ap.add_argument("--tables", default="grievance_history,grievances")
    ap.add_argument("--sleep", type=float, default=0.0, help="per-row delay (rate-limit for real APIs)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-embed every row, not only NULL embeddings")
    args = ap.parse_args()

    provider = get_embedding_provider()
    print(f"provider={type(provider).__name__} dim={provider.dim} "
          f"({os.environ.get('EMBEDDING_PROVIDER', 'mock')})")

    kwargs = {"connect_timeout": 15}
    if os.environ.get("PGBOUNCER", "0") == "1":
        kwargs["prepare_threshold"] = None
    with psycopg.connect(_dsn(), **kwargs) as conn:
        for table in [t.strip() for t in args.tables.split(",") if t.strip()]:
            if table not in TABLES:
                print(f"skip unknown table {table!r}")
                continue
            backfill_table(conn, table, provider,
                           batch_size=args.batch_size, sleep=args.sleep, dry_run=args.dry_run,
                           force=args.force)
    print("backfill complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
