"""Offline, DB-free catalog provider for unit tests and the mock LLM path.

Subclasses CatalogProvider and overrides reload() so it never touches psycopg.
Can be built from the seed-data fixtures CSVs so offline tests use the same
category/department/policy data as the live Postgres catalog.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from catalog import CategoryRecord, CatalogProvider, DepartmentRecord


def _as_bool(v: str) -> bool:
    return str(v).strip().lower() in ("1", "true", "t", "yes", "y")


class StaticCatalogProvider(CatalogProvider):
    def __init__(
        self,
        categories: dict[str, CategoryRecord],
        departments: dict[str, DepartmentRecord],
        talukas: set[str],
    ) -> None:
        super().__init__(dsn="static://offline")
        self._preload = (categories, departments, talukas)

    def reload(self) -> None:  # override: no DB
        cats, depts, talukas = self._preload
        self._categories = dict(cats)
        self._departments = dict(depts)
        self._talukas = set(talukas)
        self._loaded = True

    @classmethod
    def from_fixtures(cls, base_dir: str | Path) -> "StaticCatalogProvider":
        base = Path(base_dir)
        cats: dict[str, CategoryRecord] = {}
        with open(base / "grievance_category_master.csv", newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                cats[row["category_id"]] = CategoryRecord(
                    category_id=row["category_id"],
                    category=row["category"],
                    subcategory=row["subcategory"],
                    responsible_department_id=row["responsible_department_id"],
                    sla_days=int(row["sla_days"]),
                    sensitive=_as_bool(row["sensitive"]),
                    identity_hiding=_as_bool(row["identity_hiding"]),
                    default_priority=row["default_priority"],
                    auto_resolution_allowed=_as_bool(row["auto_resolution_allowed"]),
                )
        depts: dict[str, DepartmentRecord] = {}
        with open(base / "department_directory.csv", newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                depts[row["department_id"]] = DepartmentRecord(
                    department_id=row["department_id"],
                    department_name=row["department_name"],
                    is_real_contact=_as_bool(row["is_real_contact"]),
                )
        talukas = _load_talukas_from_history(base / "mock_grievance_history.csv")
        return cls(cats, depts, talukas)


def _load_talukas_from_history(history_csv: Path) -> set[str]:
    """Derive distinct taluka names from the synthetic history fixture (offline)."""
    if not history_csv.exists():
        return set()
    out: set[str] = set()
    with open(history_csv, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        col = next((c for c in (reader.fieldnames or []) if "taluka" in c.lower()), None)
        if col:
            for row in reader:
                v = (row.get(col) or "").strip()
                if v:
                    out.add(v)
    return out


__all__ = ["StaticCatalogProvider"]
