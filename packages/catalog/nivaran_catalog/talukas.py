"""Stable T001–T016 ids for the 16 Nanded district talukas."""

from __future__ import annotations

# Alphabetical assignment so seed and migrations stay deterministic.
TALUKA_NAMES: tuple[str, ...] = (
    "Ardhapur",
    "Bhokar",
    "Biloli",
    "Degloor",
    "Dharmabad",
    "Hadgaon",
    "Himayatnagar",
    "Kandhar",
    "Kinwat",
    "Loha",
    "Mahur",
    "Mudkhed",
    "Mukhed",
    "Naigaon",
    "Nanded",
    "Umri",
)

TALUKA_IDS: dict[str, str] = {
    name: f"T{index:03d}" for index, name in enumerate(TALUKA_NAMES, start=1)
}
TALUKA_NAMES_BY_ID: dict[str, str] = {tid: name for name, tid in TALUKA_IDS.items()}


def taluka_id_for_name(name: str | None) -> str | None:
    if not name:
        return None
    return TALUKA_IDS.get(name.strip())


def taluka_name_for_id(taluka_id: str | None) -> str | None:
    if not taluka_id:
        return None
    return TALUKA_NAMES_BY_ID.get(taluka_id.strip())
