"""Offline tests for the embedding backfill + providers (no DB, no network)."""

from __future__ import annotations

import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import backfill_embeddings as bf  # noqa: E402
from embeddings import MockEmbeddingProvider, get_embedding_provider  # noqa: E402


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else (0,)


class FakeConn:
    """Minimal psycopg-like stub for backfill_table."""

    def __init__(self, rows):
        self.text = dict(rows)          # id -> text (embedding NULL initially)
        self.embedded: dict[str, str] = {}
        self.commits = 0

    def execute(self, sql, params=None):
        s = " ".join(sql.split())
        if s.startswith("SELECT count(*)"):
            nulls = [i for i in self.text if i not in self.embedded]
            return FakeCursor([(len(nulls),)])
        if s.startswith("SELECT grievance_id"):
            limit = params[0]
            pending = [(i, self.text[i]) for i in self.text if i not in self.embedded][:limit]
            return FakeCursor(pending)
        if s.startswith("UPDATE"):
            literal, row_id = params
            self.embedded[row_id] = literal
            return FakeCursor([])
        return FakeCursor([])

    def commit(self):
        self.commits += 1


def test_provider_aliases_and_dim():
    assert isinstance(get_embedding_provider("hashing"), MockEmbeddingProvider)
    assert isinstance(get_embedding_provider("mock"), MockEmbeddingProvider)
    v = get_embedding_provider("hashing").embed("water pipe leak")
    assert len(v) == 1536


def test_backfill_embeds_all_null_rows_then_is_idempotent():
    conn = FakeConn([("H1", "water leak near market"), ("H2", "garbage not collected"), ("H3", "pothole on road")])
    provider = get_embedding_provider("hashing")

    updated = bf.backfill_table(conn, "grievance_history", provider, batch_size=2, sleep=0.0, dry_run=False)
    assert updated == 3
    assert set(conn.embedded) == {"H1", "H2", "H3"}
    assert conn.commits >= 1

    # Resume-safe: a second pass finds no NULL rows and updates nothing.
    again = bf.backfill_table(conn, "grievance_history", provider, batch_size=2, sleep=0.0, dry_run=False)
    assert again == 0


def test_backfill_dry_run_writes_nothing():
    conn = FakeConn([("H1", "x"), ("H2", "y")])
    updated = bf.backfill_table(conn, "grievance_history", get_embedding_provider("hashing"),
                                batch_size=10, sleep=0.0, dry_run=True)
    assert updated == 2
    assert conn.embedded == {}  # dry run never writes


def test_gemini_provider_parses_and_normalizes(monkeypatch):
    from embeddings import GeminiEmbeddingProvider

    class FakeResp:
        def raise_for_status(self): ...
        def json(self):
            return {"embedding": {"values": [3.0, 4.0]}}  # short vector -> padded to dim

    monkeypatch.setenv("GEMINI_API_KEY", "test")
    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResp())
    vec = GeminiEmbeddingProvider(dim=1536).embed("hello")
    assert len(vec) == 1536
    assert abs(sum(x * x for x in vec) ** 0.5 - 1.0) < 1e-6  # L2-normalized
