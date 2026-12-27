import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivaran_catalog import CatalogProvider, LOCKED_CATEGORY_IDS, scrub_text


def test_locked_ids():
    assert LOCKED_CATEGORY_IDS == {"C010", "C017", "C018", "C026", "C030"}


def test_scrub_phone():
    assert "[PHONE]" in scrub_text("call 9876543210")


def test_catalog_counts():
    catalog = CatalogProvider()
    assert len(catalog.list_categories()) == 30
    assert catalog.taluka_id("Nanded") == "T015"
