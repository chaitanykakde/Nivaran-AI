"""Live catalog grounding for the Part 1 intake agent.

Reads category_master, department_directory, and talukas from PostgreSQL.
Caches rows in memory and exposes reload() so a seed/hot-swap can refresh policy.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

LOCKED_AUTO_CLOSE_IDS = frozenset({"C010", "C017", "C018", "C026", "C030"})
FALLBACK_DEPARTMENT_ID = "D020"


def _normalize_dsn(raw: str) -> str:
    return (
        raw.replace("postgresql+psycopg://", "postgresql://")
        .replace("postgresql+psycopg2://", "postgresql://")
    )


def default_dsn() -> str:
    env = os.environ.get("DATABASE_URL") or os.environ.get("CATALOG_DATABASE_URL")
    if env:
        return _normalize_dsn(env)
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5433")
    db = os.environ.get("POSTGRES_DB", "nivaran")
    user = os.environ.get("POSTGRES_USER", "nivaran")
    password = os.environ.get("POSTGRES_PASSWORD", "nivaran_dev_only")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


@dataclass(frozen=True)
class CategoryRecord:
    category_id: str
    category: str
    subcategory: str
    responsible_department_id: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    default_priority: str
    auto_resolution_allowed: bool


@dataclass(frozen=True)
class DepartmentRecord:
    department_id: str
    department_name: str
    is_real_contact: bool


class CatalogProvider:
    """In-memory catalog backed by PostgreSQL."""

    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = _normalize_dsn(dsn) if dsn else default_dsn()
        self._categories: dict[str, CategoryRecord] = {}
        self._departments: dict[str, DepartmentRecord] = {}
        self._talukas: set[str] = set()
        self._loaded = False

    def reload(self) -> None:
        import psycopg

        with psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT category_id, category, subcategory, responsible_department_id,
                           sla_days, sensitive, identity_hiding, default_priority,
                           auto_resolution_allowed
                    FROM category_master
                    """
                )
                categories = {
                    row[0]: CategoryRecord(
                        category_id=row[0],
                        category=row[1],
                        subcategory=row[2],
                        responsible_department_id=row[3],
                        sla_days=row[4],
                        sensitive=row[5],
                        identity_hiding=row[6],
                        default_priority=row[7],
                        auto_resolution_allowed=row[8],
                    )
                    for row in cur.fetchall()
                }
                cur.execute(
                    """
                    SELECT department_id, department_name, is_real_contact
                    FROM department_directory
                    """
                )
                departments = {
                    row[0]: DepartmentRecord(
                        department_id=row[0],
                        department_name=row[1],
                        is_real_contact=row[2],
                    )
                    for row in cur.fetchall()
                }
                cur.execute("SELECT taluka_name FROM talukas")
                talukas = {row[0] for row in cur.fetchall()}

        self._categories = categories
        self._departments = departments
        self._talukas = talukas
        self._loaded = True

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.reload()

    def get_category(self, category_id: str) -> CategoryRecord | None:
        self._ensure_loaded()
        return self._categories.get(category_id)

    def get_department(self, department_id: str) -> DepartmentRecord | None:
        self._ensure_loaded()
        return self._departments.get(department_id)

    def list_talukas(self) -> list[str]:
        self._ensure_loaded()
        return sorted(self._talukas)

    def resolve_department(self, department_id: str | None) -> str:
        self._ensure_loaded()
        if department_id and department_id in self._departments:
            return department_id
        return FALLBACK_DEPARTMENT_ID

    def route_category(self, category_id: str) -> str:
        category = self.get_category(category_id)
        if category is None:
            return FALLBACK_DEPARTMENT_ID
        return self.resolve_department(category.responsible_department_id)

    def requires_masked_relay(self, category_id: str) -> bool:
        category = self.get_category(category_id)
        if category is None:
            return True
        return category.sensitive or category.identity_hiding

    def auto_close_locked(self, category_id: str) -> bool:
        if category_id in LOCKED_AUTO_CLOSE_IDS:
            return True
        category = self.get_category(category_id)
        if category is None:
            return True
        return (
            category.sensitive
            or category.identity_hiding
            or not category.auto_resolution_allowed
        )

    def snapshot(self) -> dict[str, Any]:
        self._ensure_loaded()
        return {
            "categories": len(self._categories),
            "departments": len(self._departments),
            "talukas": len(self._talukas),
        }

    def list_categories(self) -> list[CategoryRecord]:
        self._ensure_loaded()
        return list(self._categories.values())

    def list_departments(self) -> list[DepartmentRecord]:
        self._ensure_loaded()
        return list(self._departments.values())

    def projection(self) -> dict[str, Any]:
        """Compact, ID-locked catalog projection handed to the LLM (no PII)."""
        self._ensure_loaded()
        return {
            "categories": [
                {
                    "category_id": c.category_id,
                    "label": f"{c.category} / {c.subcategory}",
                    "sensitive": c.sensitive,
                    "identity_hiding": c.identity_hiding,
                }
                for c in self._categories.values()
            ],
            "talukas": sorted(self._talukas),
        }
