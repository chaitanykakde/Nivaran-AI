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

import psycopg

from embeddings import get_embedding_provider
from rag import to_pgvector_literal

TABLES = {
    "grievance_history": ("grievance_id", "complaint_text"),
    "grievances": ("grievance_id", "COALESCE(scrubbed_summary, '')"),
}


def _dsn() -> str:
    dsn = os.environ.get("DATABASE_URL") or os.environ.get("CATALOG_DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL is required")
    return dsn.replace("postgresql+psycopg://", "postgresql://")


def _null_count(conn, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {table} WHERE embedding IS NULL").fetchone()[0]


def backfill_table(conn, table: str, provider, *, batch_size: int, sleep: float, dry_run: bool) -> int:
    id_col, text_expr = TABLES[table]
    total = 0
    before = _null_count(conn, table)
    print(f"[{table}] embedding IS NULL before: {before}")
    while True:
        rows = conn.execute(
            f"SELECT {id_col}, {text_expr} FROM {table} WHERE embedding IS NULL LIMIT %s",
            (batch_size,),
        ).fetchall()
        if not rows:
            break
        for row_id, text in rows:
            vec = provider.embed(text or "")
            if not dry_run:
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
    after = _null_count(conn, table)
    print(f"[{table}] embedding IS NULL after: {after} | updated: {total}")
    return total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-size", type=int, default=200)
    ap.add_argument("--tables", default="grievance_history,grievances")
    ap.add_argument("--sleep", type=float, default=0.0, help="per-row delay (rate-limit for real APIs)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    provider = get_embedding_provider()
    print(f"provider={type(provider).__name__} dim={provider.dim} "
          f"({os.environ.get('EMBEDDING_PROVIDER', 'mock')})")

    with psycopg.connect(_dsn(), connect_timeout=15) as conn:
        for table in [t.strip() for t in args.tables.split(",") if t.strip()]:
            if table not in TABLES:
                print(f"skip unknown table {table!r}")
                continue
            backfill_table(conn, table, provider,
                           batch_size=args.batch_size, sleep=args.sleep, dry_run=args.dry_run)
    print("backfill complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
