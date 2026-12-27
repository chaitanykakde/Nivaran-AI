"""Fixture presence, catalog integrity, and idempotent seed checks."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_PKG_DIR = Path(__file__).resolve().parents[1]
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

import loader  # noqa: E402

FIXTURES = _PKG_DIR / "fixtures"
REQUIRED_FIXTURES = (
    "grievance_category_master.csv",
    "department_directory.csv",
    "mock_grievance_history.csv",
)
PROTECTED = ("C010", "C017", "C018", "C026", "C030")


def test_three_csv_fixtures_exist():
    for name in REQUIRED_FIXTURES:
        path = FIXTURES / name
        assert path.is_file(), f"missing fixture: {path}"


def test_fixture_row_counts_and_fk_integrity():
    departments = loader.load_departments(FIXTURES / "department_directory.csv")
    categories = loader.load_categories(FIXTURES / "grievance_category_master.csv")
    history = loader.load_history(FIXTURES / "mock_grievance_history.csv")

    assert len(departments) == 20
    assert len(categories) == 30
    assert len(history) == 800
    assert "D020" in departments
    assert {c.category_id for c in categories.values()} == {f"C{n:03d}" for n in range(1, 31)}
    assert {d.department_id for d in departments.values()} == {f"D{n:03d}" for n in range(1, 21)}

    for cat in categories.values():
        assert cat.responsible_department_id in departments
    for row in history:
        assert row.category_id in categories
        assert loader.resolve_department(row.department_id, departments) in departments

    talukas = {row.broad_location_taluka for row in history}
    assert len(talukas) == 16

    report = loader.validate_all(FIXTURES)
    assert report.ok, report.errors
    assert report.history_count == 800


def test_protected_category_flags_are_preserved():
    categories = loader.load_categories(FIXTURES / "grievance_category_master.csv")
    for cat_id in PROTECTED:
        cat = categories[cat_id]
        assert cat.sensitive is True
        assert cat.identity_hiding is True
        assert cat.auto_resolution_allowed is False


def test_departments_are_sandbox_contacts():
    departments = loader.load_departments(FIXTURES / "department_directory.csv")
    assert all(dept.is_real_contact is False for dept in departments.values())


def _db_available() -> bool:
    try:
        import psycopg
    except ImportError:
        return False
    dsn = os.environ.get("DATABASE_URL", "postgresql://nivaran:nivaran_dev_only@localhost:5433/nivaran")
    dsn = dsn.replace("postgresql+psycopg://", "postgresql://")
    try:
        with psycopg.connect(dsn, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _db_available(), reason="local Postgres on 5433 is not available")
def test_seeder_is_idempotent():
    import seed

    dsn = seed.default_dsn()
    first = seed.seed_database(FIXTURES, dsn, apply_ddl=True)
    second = seed.seed_database(FIXTURES, dsn, apply_ddl=False)

    assert first == second
    assert first["departments"] == 20
    assert first["categories"] == 30
    assert first["history"] == 800
    assert first["talukas"] == 16
