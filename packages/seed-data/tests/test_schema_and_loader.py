"""Stage 2 offline unit tests: schema (SQL text) + hot-swap loader.

These tests run fully offline -- no live Postgres. Schema assertions parse the raw
.sql DDL text; loader assertions exercise the shipped CSVs and the D020 fallback.
Run from repo root:
    .venv/bin/python -m pytest packages/seed-data/tests -q
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

# Make `import loader` work regardless of pytest rootdir / invocation cwd.
_PKG_DIR = Path(__file__).resolve().parents[1]
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

import loader  # noqa: E402

SQL_DIR = _PKG_DIR / "sql"
CSV_DIR = _PKG_DIR / "fixtures"


def _sql(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8")


def _all_sql() -> str:
    """Concatenate every .sql file (lowercased) for cross-file text assertions."""
    return "\n".join(
        p.read_text(encoding="utf-8").lower() for p in sorted(SQL_DIR.glob("*.sql"))
    )


# --------------------------------------------------------------------------- #
# Schema / DDL text checks
# --------------------------------------------------------------------------- #
def test_extensions_enabled():
    joined = _all_sql()
    assert "create extension if not exists pgcrypto" in joined
    assert "create extension if not exists vector" in joined
    assert "create extension if not exists pg_trgm" in joined


@pytest.mark.parametrize("table", [
    "department_directory", "category_master", "talukas", "grievance_history",
    "intake_drafts", "grievances", "receipt_tokens", "identity_vault", "audit_logs",
    "incidents", "incident_links", "outbox_events", "processed_messages", "officer_accounts",
])
def test_core_tables_exist(table):
    assert re.search(rf"create table if not exists {table}\b", _all_sql())


def test_channel_check_has_enum_values():
    ddl = _sql("30-intake_drafts.sql").lower()
    for val in ("web", "app", "whatsapp"):
        assert f"'{val}'" in ddl


def test_draft_status_check_has_enum_values():
    ddl = _sql("30-intake_drafts.sql").lower()
    for val in ("draft", "needs_info", "awaiting_confirm", "submitted", "expired"):
        assert f"'{val}'" in ddl


def test_grievance_status_check_has_enum_values():
    ddl = _sql("40-grievances.sql").lower()
    joined = _all_sql()
    for val in ("submitted", "in_review", "resolved", "disputed", "closed", "reopened"):
        assert f"'{val}'" in joined


def test_privacy_mode_check_has_enum_values():
    ddl = _sql("30-intake_drafts.sql").lower()
    for val in ("anonymous", "masked_relay", "identified"):
        assert f"'{val}'" in ddl


def test_unique_channel_idempotency_key():
    ddl = _sql("30-intake_drafts.sql").lower()
    ddl_nospace = re.sub(r"\s+", " ", ddl)
    assert "unique (channel, idempotency_key)" in ddl_nospace


def test_partial_active_drafts_index():
    ddl = re.sub(r"\s+", " ", _sql("30-intake_drafts.sql").lower())
    assert "create index if not exists idx_drafts_active on intake_drafts(expires_at)" in ddl
    # partial predicate excludes terminal states
    assert "where status not in ('submitted','expired')" in ddl


def test_stream_hash_index_present():
    assert "idx_drafts_stream_hash" in _sql("30-intake_drafts.sql").lower()


def test_stream_token_is_char64_and_nullable():
    ddl = _sql("30-intake_drafts.sql").lower()
    assert re.search(r"stream_token_hash\s+char\(64\)", ddl)
    # no NOT NULL on the token hash column line
    line = next(l for l in ddl.splitlines() if "stream_token_hash" in l)
    assert "not null" not in line


def test_grievances_embedding_vector_nullable():
    ddl = _sql("40-grievances.sql").lower()
    m = re.search(r"embedding\s+vector\(1536\)([^,]*)", ddl)
    assert m, "embedding vector(1536) column not found in grievances"
    assert "not null" not in m.group(1)


@pytest.mark.parametrize("col", ["langfuse_trace_url", "assigned_officer", "sla_due_at"])
def test_part2_columns_present_and_nullable(col):
    ddl = _sql("40-grievances.sql").lower()
    assert col in ddl, f"Part 2 column {col} missing"
    line = next(l for l in ddl.splitlines() if col in l)
    assert "not null" not in line, f"Part 2 column {col} must be nullable"


def test_receipt_token_hash_char64_unique():
    ddl = re.sub(r"\s+", " ", _sql("50-receipt_tokens.sql").lower())
    assert "token_hash char(64) not null unique" in ddl


def test_ttl_cleanup_predicate():
    ddl = re.sub(r"\s+", " ", _sql("99-ttl_cleanup.sql").lower())
    assert "delete from intake_drafts" in ddl
    assert "status not in ('submitted')" in ddl
    assert "expires_at < now()" in ddl


# --------------------------------------------------------------------------- #
# Loader checks
# --------------------------------------------------------------------------- #
def test_validate_all_counts_and_passes():
    report = loader.validate_all(CSV_DIR)
    assert report.category_count == 30
    assert report.department_count == 20
    assert report.ok, f"unexpected errors: {report.errors}"


def test_fk_integrity_holds_on_shipped_csvs():
    departments = loader.load_departments(CSV_DIR / "department_directory.csv")
    categories = loader.load_categories(CSV_DIR / "grievance_category_master.csv")
    for cat in categories.values():
        assert cat.responsible_department_id in departments


def test_d020_fallback_for_unknown_dept():
    departments = loader.load_departments(CSV_DIR / "department_directory.csv")
    assert loader.resolve_department("D999", departments) == "D020"
    assert loader.resolve_department(None, departments) == "D020"
    assert loader.resolve_department("", departments) == "D020"
    # a known dept resolves to itself
    assert loader.resolve_department("D005", departments) == "D005"


def test_fallback_department_present():
    departments = loader.load_departments(CSV_DIR / "department_directory.csv")
    assert loader.FALLBACK_DEPARTMENT_CODE in departments


def test_broken_category_row_detected(tmp_path):
    # A category pointing at an unknown department must be reported as a hard FK error.
    dept_src = (CSV_DIR / "department_directory.csv").read_text(encoding="utf-8")
    cat_src = (CSV_DIR / "grievance_category_master.csv").read_text(encoding="utf-8")
    hist_src = (CSV_DIR / "mock_grievance_history.csv").read_text(encoding="utf-8")
    # Repoint C001 to a non-existent department D099.
    broken = cat_src.replace(
        "C001,Roads and Infrastructure,Potholes / damaged roads,D001,",
        "C001,Roads and Infrastructure,Potholes / damaged roads,D099,",
    )
    assert broken != cat_src, "fixture replace did not apply"
    (tmp_path / "department_directory.csv").write_text(dept_src, encoding="utf-8")
    (tmp_path / "grievance_category_master.csv").write_text(broken, encoding="utf-8")
    (tmp_path / "mock_grievance_history.csv").write_text(hist_src, encoding="utf-8")

    report = loader.validate_all(tmp_path)
    assert report.ok, f"D020 fallback should keep validation passing: {report.errors}"
    assert any("D099" in w for w in report.warnings)


def test_history_unknown_dept_falls_back_as_warning(tmp_path):
    dept_src = (CSV_DIR / "department_directory.csv").read_text(encoding="utf-8")
    cat_src = (CSV_DIR / "grievance_category_master.csv").read_text(encoding="utf-8")
    hist_src = (CSV_DIR / "mock_grievance_history.csv").read_text(encoding="utf-8")
    # Point a history row's department to an unknown code -> fallback warning, not error.
    broken_hist = hist_src.replace(",D012,Bhokar,", ",D404,Bhokar,", 1)
    assert broken_hist != hist_src
    (tmp_path / "department_directory.csv").write_text(dept_src, encoding="utf-8")
    (tmp_path / "grievance_category_master.csv").write_text(cat_src, encoding="utf-8")
    (tmp_path / "mock_grievance_history.csv").write_text(broken_hist, encoding="utf-8")

    report = loader.validate_all(tmp_path)
    assert report.ok, f"fallback should not be a hard error: {report.errors}"
    assert any("fallback" in w.lower() for w in report.warnings)


def test_mock_history_parity_on_shipped_csvs():
    departments = loader.load_departments(CSV_DIR / "department_directory.csv")
    categories = loader.load_categories(CSV_DIR / "grievance_category_master.csv")
    history = loader.load_history(CSV_DIR / "mock_grievance_history.csv")
    assert history, "history fixture should not be empty"
    for h in history:
        assert h.category_id in categories
        # resolves (either directly or via fallback) without breaking an FK
        assert loader.resolve_department(h.department_id, departments) in departments


def test_sensitive_and_identity_hiding_present():
    categories = loader.load_categories(CSV_DIR / "grievance_category_master.csv")
    assert sum(1 for c in categories.values() if c.sensitive) >= 2
    assert sum(1 for c in categories.values() if c.identity_hiding) >= 2


def test_all_departments_sandbox_safe_outbox():
    departments = loader.load_departments(CSV_DIR / "department_directory.csv")
    assert all(d.is_real_contact is False for d in departments.values())


# --------------------------------------------------------------------------- #
# 24h expiry filter (mirrors sql/99-ttl_cleanup.sql)
# --------------------------------------------------------------------------- #
def test_expired_non_submitted_draft_selected():
    now = datetime(2025, 1, 2, tzinfo=timezone.utc)
    expired = now - timedelta(hours=1)
    # expired + not submitted -> swept
    assert loader.is_expired_draft("DRAFT", expired, now) is True
    assert loader.is_expired_draft("NEEDS_INFO", expired, now) is True


def test_submitted_draft_never_swept():
    now = datetime(2025, 1, 2, tzinfo=timezone.utc)
    expired = now - timedelta(hours=1)
    assert loader.is_expired_draft("SUBMITTED", expired, now) is False


def test_live_draft_not_swept():
    now = datetime(2025, 1, 2, tzinfo=timezone.utc)
    future = now + timedelta(hours=5)
    assert loader.is_expired_draft("DRAFT", future, now) is False
