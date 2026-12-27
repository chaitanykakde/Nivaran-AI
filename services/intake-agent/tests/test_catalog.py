"""CatalogProvider reads the live seeded Postgres catalog."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from catalog import LOCKED_AUTO_CLOSE_IDS, CatalogProvider  # noqa: E402


def _dsn() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql://nivaran:nivaran_dev_only@localhost:5433/nivaran",
    ).replace("postgresql+psycopg://", "postgresql://")


def _db_ready() -> bool:
    try:
        import psycopg
    except ImportError:
        return False
    try:
        with psycopg.connect(_dsn(), connect_timeout=3) as conn:
            conn.execute("SELECT COUNT(*) FROM category_master")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_ready(), reason="seeded local Postgres is not available")


def test_catalog_counts_and_reload():
    provider = CatalogProvider(_dsn())
    first = provider.snapshot()
    assert first == {"categories": 30, "departments": 20, "talukas": 16}
    provider.reload()
    assert provider.snapshot() == first


def test_routing_and_d020_fallback():
    provider = CatalogProvider(_dsn())
    assert provider.route_category("C001") == "D001"
    assert provider.route_category("C028") == "D020"
    assert provider.resolve_department("D999") == "D020"


def test_protected_categories_are_locked_from_auto_close():
    provider = CatalogProvider(_dsn())
    for category_id in sorted(LOCKED_AUTO_CLOSE_IDS):
        assert provider.auto_close_locked(category_id) is True
        assert provider.requires_masked_relay(category_id) is True
        category = provider.get_category(category_id)
        assert category is not None
        assert category.sensitive is True
        assert category.identity_hiding is True
        assert category.auto_resolution_allowed is False
