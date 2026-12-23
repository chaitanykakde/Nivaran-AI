"""Stage 2 — Schema & Hot-Swap Loader.

Constraint/column checks, Part 2 nullable columns, D020 fallback, 24h expiry.
Imports the offline seed-data loader and reads the DDL text directly.
"""

from __future__ import annotations

import pathlib
import sys
from datetime import datetime, timedelta, timezone

REPO = pathlib.Path(__file__).resolve().parents[3]
SEED = REPO / "packages" / "seed-data"
SQL = SEED / "sql"
if str(SEED) not in sys.path:
    sys.path.insert(0, str(SEED))

import loader  # noqa: E402  (from packages/seed-data/loader.py)


# --- loader: FK integrity, D020 fallback, counts --------------------------

def test_masters_load_with_expected_counts():
    depts = loader.load_departments()
    cats = loader.load_categories()
    assert len(depts) == 20
    assert len(cats) == 30
    assert "D020" in depts


def test_resolve_department_d020_fallback():
    depts = loader.load_departments()
    assert loader.resolve_department("D003", depts) == "D003"
    assert loader.resolve_department("D999", depts) == "D020"  # unknown -> fallback
    assert loader.resolve_department(None, depts) == "D020"


def test_validate_all_is_clean():
    report = loader.validate_all()
    assert report.ok, f"validation errors: {report.errors}"


def test_24h_expiry_predicate():
    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    past = now - timedelta(hours=25)
    future = now + timedelta(hours=1)
    assert loader.is_expired_draft("DRAFT", past, now) is True
    assert loader.is_expired_draft("SUBMITTED", past, now) is False  # submitted never purged
    assert loader.is_expired_draft("DRAFT", future, now) is False


# --- DDL text: constraints & nullable Part 2 columns ----------------------

def _all_sql() -> str:
    return "\n".join(p.read_text() for p in sorted(SQL.glob("*.sql"))).lower()


def test_extensions_enabled():
    sql = _all_sql()
    assert "create extension if not exists pgcrypto" in sql
    assert "create extension if not exists vector" in sql


def test_core_tables_present():
    sql = _all_sql()
    for table in (
        "department_directory", "category_master", "talukas", "grievance_history",
        "intake_drafts", "grievances", "receipt_tokens", "identity_vault", "audit_logs",
    ):
        assert f"create table {table}" in sql or f"create table if not exists {table}" in sql


def test_enum_check_values_in_ddl():
    sql = _all_sql()
    assert "'web','app','whatsapp'" in sql.replace(" ", "")
    for status in ("draft", "needs_info", "awaiting_confirm", "submitted", "expired"):
        assert f"'{status}'" in sql


def test_idempotency_unique_and_partial_index():
    sql = _all_sql()
    assert "unique (channel, idempotency_key)" in sql or "unique(channel, idempotency_key)" in sql
    assert "idx_drafts_active" in sql  # partial index on active drafts
    assert "if not exists idx_drafts_active" in sql


def test_grievances_embedding_and_part2_columns_are_nullable():
    import re
    text = re.sub(r"\s+", " ", (SQL / "40-grievances.sql").read_text().lower())
    # embedding exists but is NOT NOT-NULL (Part 2, stays NULL in Part 1)
    assert "embedding vector(1536)" in text
    assert "embedding vector(1536) not null" not in text
    # Part 2 columns exist and are nullable
    for col in ("langfuse_trace_url", "assigned_officer", "sla_due_at"):
        assert col in text
        assert f"{col} text not null" not in text
        assert f"{col} timestamptz not null" not in text


def test_token_hash_columns_are_char64():
    sql = _all_sql()
    assert "char(64)" in sql  # stream_token_hash / receipt token_hash
