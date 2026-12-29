"""CatalogProvider: O(1) lookups with TTL cache and optional DB re-verification."""

from __future__ import annotations

import csv
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .locks import FALLBACK_DEPARTMENT_ID, LOCKED_CATEGORY_IDS
from .talukas import TALUKA_IDS, taluka_id_for_name

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_FIXTURES = _REPO_ROOT / "packages" / "seed-data" / "fixtures"


@dataclass(frozen=True)
class CategoryPolicy:
    category_id: str
    category_name: str
    department_id: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    auto_resolution_allowed: bool
    default_priority: str = "MEDIUM"

    @property
    def locked(self) -> bool:
        return (
            self.category_id in LOCKED_CATEGORY_IDS
            or self.sensitive
            or self.identity_hiding
            or not self.auto_resolution_allowed
        )


@dataclass(frozen=True)
class DepartmentRecord:
    department_id: str
    department_name: str
    is_real_contact: bool
    is_active: bool = True


@dataclass(frozen=True)
class TalukaRecord:
    taluka_id: str
    taluka_name: str
    is_active: bool = True


def _to_bool(raw: str | bool | None) -> bool:
    if isinstance(raw, bool):
        return raw
    return str(raw or "").strip().lower() in {"true", "t", "1", "yes", "y"}


class CatalogProvider:
    """In-process catalog cache. DB rows win when a connection factory is set."""

    def __init__(
        self,
        *,
        fixtures_dir: Path | None = None,
        ttl_seconds: float = 30.0,
        db_loader: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._fixtures_dir = Path(
            fixtures_dir
            or os.environ.get("SEED_DATA_DIR")
            or _DEFAULT_FIXTURES
        )
        self._ttl = ttl_seconds
        self._db_loader = db_loader
        self._loaded_at = 0.0
        self._categories: dict[str, CategoryPolicy] = {}
        self._departments: dict[str, DepartmentRecord] = {}
        self._talukas_by_name: dict[str, TalukaRecord] = {}
        self._talukas_by_id: dict[str, TalukaRecord] = {}
        self.policy_version = None
        self._policy_checksum = None
        self.reload()

    def _refresh_live(self):
        from . import live_policy
        if not live_policy.enabled():
            return False
        engine = live_policy.current()
        if engine is None:
            return False
        if engine.checksum != self._policy_checksum:
            files = engine.document["files"]
            self._categories = {r["category_id"]: CategoryPolicy(
                category_id=r["category_id"],category_name=r["category"]+" — "+r["subcategory"],
                department_id=r["responsible_department_id"],sla_days=r["sla_days"],sensitive=r["sensitive"],
                identity_hiding=r["identity_hiding"],auto_resolution_allowed=r["auto_resolution_allowed"],
                default_priority=r["default_priority"]) for r in files["grievance_category_master.csv"]}
            self._departments = {r["department_id"]: DepartmentRecord(r["department_id"],r["department_name"],False)
                                 for r in files["department_directory.csv"]}
            self._talukas_by_name = {name:TalukaRecord(tid,name) for name,tid in TALUKA_IDS.items()}
            self._talukas_by_id = {r.taluka_id:r for r in self._talukas_by_name.values()}
            self._policy_checksum,self.policy_version = engine.checksum,engine.version
        return True

    def _redis(self):
        url = os.environ.get("REDIS_URL")
        if not url:
            return None
        try:
            import redis
        except Exception:
            return None
        try:
            return redis.Redis.from_url(url, socket_timeout=1.0)
        except Exception:
            return None

    def reload(self) -> None:
        if self._refresh_live():
            return
        client = self._redis()
        if client is not None:
            try:
                client.set("nivaran:lock:catalog", "1", nx=True, ex=5)
                cached = client.get("nivaran:catalog:v1")
                if cached:
                    payload = json.loads(cached)
                    self._categories = {
                        k: CategoryPolicy(**v) for k, v in payload["categories"].items()
                    }
                    self._departments = {
                        k: DepartmentRecord(**v) for k, v in payload["departments"].items()
                    }
                    self._talukas_by_name = {
                        k: TalukaRecord(**v) for k, v in payload["talukas_by_name"].items()
                    }
                    self._talukas_by_id = {
                        k: TalukaRecord(**v) for k, v in payload["talukas_by_id"].items()
                    }
                    self._loaded_at = time.monotonic()
                    return
            except Exception:
                pass
        snapshot = self._db_loader() if self._db_loader else None
        if snapshot:
            self._ingest_snapshot(snapshot)
        else:
            self._ingest_fixtures()
        self._loaded_at = time.monotonic()
        if client is not None:
            try:
                payload = {
                    "categories": {k: v.__dict__ for k, v in self._categories.items()},
                    "departments": {k: v.__dict__ for k, v in self._departments.items()},
                    "talukas_by_name": {k: v.__dict__ for k, v in self._talukas_by_name.items()},
                    "talukas_by_id": {k: v.__dict__ for k, v in self._talukas_by_id.items()},
                }
                client.setex("nivaran:catalog:v1", int(self._ttl), json.dumps(payload))
            except Exception:
                pass

    def invalidate(self) -> None:
        client = self._redis()
        if client is not None:
            try:
                client.delete("nivaran:catalog:v1")
            except Exception:
                pass
        self.reload()

    def _maybe_refresh(self) -> None:
        if self._refresh_live():
            return
        if (time.monotonic() - self._loaded_at) >= self._ttl:
            self.reload()

    def _ingest_fixtures(self) -> None:
        departments: dict[str, DepartmentRecord] = {}
        with (self._fixtures_dir / "department_directory.csv").open(encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                dept_id = row["department_id"].strip()
                departments[dept_id] = DepartmentRecord(
                    department_id=dept_id,
                    department_name=row["department_name"].strip(),
                    is_real_contact=_to_bool(row.get("is_real_contact")),
                )
        categories: dict[str, CategoryPolicy] = {}
        with (self._fixtures_dir / "grievance_category_master.csv").open(encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                cat_id = row["category_id"].strip()
                dept_id = row["responsible_department_id"].strip()
                if dept_id not in departments:
                    dept_id = FALLBACK_DEPARTMENT_ID
                categories[cat_id] = CategoryPolicy(
                    category_id=cat_id,
                    category_name=f"{row['category'].strip()} — {row['subcategory'].strip()}",
                    department_id=dept_id,
                    sla_days=int(row["sla_days"]),
                    sensitive=_to_bool(row.get("sensitive")),
                    identity_hiding=_to_bool(row.get("identity_hiding")),
                    auto_resolution_allowed=_to_bool(row.get("auto_resolution_allowed")),
                    default_priority=(row.get("default_priority") or "MEDIUM").strip().upper(),
                )
        talukas_by_name: dict[str, TalukaRecord] = {}
        talukas_by_id: dict[str, TalukaRecord] = {}
        for name, taluka_id in TALUKA_IDS.items():
            rec = TalukaRecord(taluka_id=taluka_id, taluka_name=name)
            talukas_by_name[name] = rec
            talukas_by_id[taluka_id] = rec
        self._departments = departments
        self._categories = categories
        self._talukas_by_name = talukas_by_name
        self._talukas_by_id = talukas_by_id

    def _ingest_snapshot(self, snapshot: dict[str, Any]) -> None:
        self._departments = snapshot["departments"]
        self._categories = snapshot["categories"]
        self._talukas_by_name = snapshot["talukas_by_name"]
        self._talukas_by_id = snapshot["talukas_by_id"]

    def category(self, category_id: str | None) -> CategoryPolicy | None:
        self._maybe_refresh()
        if not category_id:
            return None
        return self._categories.get(category_id)

    def require_category(self, category_id: str | None) -> CategoryPolicy:
        policy = self.category(category_id)
        if policy is None:
            raise KeyError(f"unknown category_id: {category_id!r}")
        return policy

    def department(self, department_id: str | None) -> DepartmentRecord | None:
        self._maybe_refresh()
        if not department_id:
            return None
        return self._departments.get(department_id)

    def resolve_department(self, department_id: str | None) -> str:
        rec = self.department(department_id)
        if rec is None or not rec.is_active:
            return FALLBACK_DEPARTMENT_ID
        return rec.department_id

    def taluka_by_name(self, name: str | None) -> TalukaRecord | None:
        self._maybe_refresh()
        if not name:
            return None
        return self._talukas_by_name.get(name.strip())

    def taluka_id(self, name_or_id: str | None) -> str | None:
        if not name_or_id:
            return None
        value = name_or_id.strip()
        if value in self._talukas_by_id:
            return value
        rec = self.taluka_by_name(value)
        return rec.taluka_id if rec else taluka_id_for_name(value)

    def list_taluka_names(self) -> list[str]:
        self._maybe_refresh()
        return [rec.taluka_name for rec in self._talukas_by_id.values()]

    def list_categories(self) -> list[CategoryPolicy]:
        self._maybe_refresh()
        return [self._categories[k] for k in sorted(self._categories)]

    def list_departments(self) -> list[DepartmentRecord]:
        self._maybe_refresh()
        return [self._departments[k] for k in sorted(self._departments)]


def _cell(row, key, index):
    if isinstance(row, dict):
        return row[key]
    return row[index]


def load_catalog_from_db(conn) -> dict[str, Any]:
    """Build a CatalogProvider snapshot from live Postgres rows."""
    departments: dict[str, DepartmentRecord] = {}
    for row in conn.execute(
        "SELECT department_id, department_name, is_real_contact FROM department_directory"
    ):
        dept_id = _cell(row, "department_id", 0)
        departments[dept_id] = DepartmentRecord(
            department_id=dept_id,
            department_name=_cell(row, "department_name", 1),
            is_real_contact=bool(_cell(row, "is_real_contact", 2)),
        )
    categories: dict[str, CategoryPolicy] = {}
    for row in conn.execute(
        """
        SELECT category_id, category, subcategory, responsible_department_id, sla_days,
               sensitive, identity_hiding, auto_resolution_allowed, default_priority
        FROM category_master
        """
    ):
        cat_id = _cell(row, "category_id", 0)
        categories[cat_id] = CategoryPolicy(
            category_id=cat_id,
            category_name=f"{_cell(row, 'category', 1)} — {_cell(row, 'subcategory', 2)}",
            department_id=_cell(row, "responsible_department_id", 3),
            sla_days=int(_cell(row, "sla_days", 4)),
            sensitive=bool(_cell(row, "sensitive", 5)),
            identity_hiding=bool(_cell(row, "identity_hiding", 6)),
            auto_resolution_allowed=bool(_cell(row, "auto_resolution_allowed", 7)),
            default_priority=_cell(row, "default_priority", 8) or "MEDIUM",
        )
    talukas_by_name: dict[str, TalukaRecord] = {}
    talukas_by_id: dict[str, TalukaRecord] = {}
    cols = {
        _cell(r, "column_name", 0)
        for r in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'talukas'"
        )
    }
    if "taluka_id" in cols:
        rows = conn.execute("SELECT taluka_id, taluka_name FROM talukas")
        for row in rows:
            taluka_id = _cell(row, "taluka_id", 0)
            taluka_name = _cell(row, "taluka_name", 1)
            rec = TalukaRecord(taluka_id=taluka_id or taluka_id_for_name(taluka_name) or "", taluka_name=taluka_name)
            talukas_by_name[taluka_name] = rec
            if rec.taluka_id:
                talukas_by_id[rec.taluka_id] = rec
    else:
        for row in conn.execute("SELECT taluka_name FROM talukas"):
            taluka_name = _cell(row, "taluka_name", 0)
            taluka_id = taluka_id_for_name(taluka_name) or ""
            rec = TalukaRecord(taluka_id=taluka_id, taluka_name=taluka_name)
            talukas_by_name[taluka_name] = rec
            if taluka_id:
                talukas_by_id[taluka_id] = rec
    return {
        "departments": departments,
        "categories": categories,
        "talukas_by_name": talukas_by_name,
        "talukas_by_id": talukas_by_id,
    }
