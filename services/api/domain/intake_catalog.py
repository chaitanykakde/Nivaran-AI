"""Live or fixture catalog used by Intake Agent tools."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from pathlib import Path

from nivaran_catalog.talukas import TALUKA_IDS, TALUKA_NAMES, scan_taluka, taluka_id_for_name


@dataclass(frozen=True)
class CatalogCategory:
    category_id: str
    label: str
    department_id: str
    default_priority: str
    sensitive: bool
    identity_hiding: bool


class IntakeCatalog:
    def __init__(self, categories: dict[str, CatalogCategory], talukas: dict[str, str]) -> None:
        self.categories = categories
        self.talukas = talukas  # name -> id

    def get(self, category_id: str | None) -> CatalogCategory | None:
        if not category_id:
            return None
        return self.categories.get(category_id)

    def taluka_id(self, name: str | None) -> str | None:
        if not name:
            return None
        if name in self.talukas.values():
            return name
        return self.talukas.get(name) or taluka_id_for_name(name)

    def taluka_name(self, taluka_id: str | None) -> str | None:
        if not taluka_id:
            return None
        for name, tid in self.talukas.items():
            if tid == taluka_id:
                return name
        return None

    def search(self, query: str, limit: int = 5) -> list[dict]:
        q = (query or "").lower()
        scored: list[tuple[int, CatalogCategory]] = []
        for cat in self.categories.values():
            hay = f"{cat.category_id} {cat.label} {cat.department_id}".lower()
            score = sum(1 for tok in q.replace("/", " ").split() if len(tok) > 2 and tok in hay)
            if cat.category_id.lower() in q:
                score += 5
            if score:
                scored.append((score, cat))
        scored.sort(key=lambda item: (-item[0], item[1].category_id))
        hits = [c for _, c in scored[: max(1, min(limit, 8))]]
        if not hits:
            hits = list(self.categories.values())[:limit]
        return [
            {
                "category_id": c.category_id,
                "label": c.label,
                "department_id": c.department_id,
                "default_priority": c.default_priority,
                "is_sensitive_hint": bool(c.sensitive or c.identity_hiding),
            }
            for c in hits
        ]


def _from_csv() -> IntakeCatalog:
    root = Path(__file__).resolve().parents[3]
    path = root / "packages" / "seed-data" / "csv" / "grievance_category_master.csv"
    cats: dict[str, CatalogCategory] = {}
    with path.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            cats[row["category_id"]] = CatalogCategory(
                category_id=row["category_id"],
                label=f"{row['category']} / {row['subcategory']}",
                department_id=row["responsible_department_id"],
                default_priority=row["default_priority"],
                sensitive=row["sensitive"].strip().lower() in {"1", "true", "t", "yes"},
                identity_hiding=row["identity_hiding"].strip().lower() in {"1", "true", "t", "yes"},
            )
    talukas = {name: TALUKA_IDS[name] for name in TALUKA_NAMES}
    return IntakeCatalog(cats, talukas)


def _from_db(dsn: str) -> IntakeCatalog:
    import psycopg

    kwargs = {}
    if os.environ.get("PGBOUNCER", "0") == "1":
        kwargs["prepare_threshold"] = None
    cats: dict[str, CatalogCategory] = {}
    talukas: dict[str, str] = {}
    with psycopg.connect(dsn.replace("postgresql+psycopg://", "postgresql://"), **kwargs) as conn:
        for row in conn.execute(
            """
            SELECT category_id, category, subcategory, responsible_department_id,
                   default_priority, sensitive, identity_hiding
            FROM category_master
            """
        ):
            cats[row[0]] = CatalogCategory(
                category_id=row[0],
                label=f"{row[1]} / {row[2]}",
                department_id=row[3],
                default_priority=row[4],
                sensitive=bool(row[5]),
                identity_hiding=bool(row[6]),
            )
        for row in conn.execute("SELECT taluka_name, taluka_id FROM talukas"):
            talukas[row[0]] = row[1] or TALUKA_IDS.get(row[0], "")
    if not cats:
        raise RuntimeError("category_master is empty")
    return IntakeCatalog(cats, talukas or {name: TALUKA_IDS[name] for name in TALUKA_NAMES})


_CACHE: IntakeCatalog | None = None


def load_intake_catalog() -> IntakeCatalog:
    global _CACHE
    from nivaran_catalog import live_policy
    engine = live_policy.current()
    if engine is not None:
        rows = engine.document["files"]["grievance_category_master.csv"]
        return IntakeCatalog({r["category_id"]: CatalogCategory(r["category_id"],r["category"]+" / "+r["subcategory"],
            r["responsible_department_id"],r["default_priority"],r["sensitive"],r["identity_hiding"]) for r in rows},dict(TALUKA_IDS))
    if _CACHE is not None:
        return _CACHE
    dsn = os.environ.get("DATABASE_URL")
    if dsn and os.environ.get("NIVARAN_DB_PERSIST") == "1":
        _CACHE = _from_db(dsn)
    else:
        _CACHE = _from_csv()
    return _CACHE


OUT_OF_DISTRICT_PLACES = frozenset({
    "pune", "mumbai", "bombay", "thane", "navi mumbai", "nagpur", "nashik",
    "aurangabad", "chhatrapati sambhajinagar", "sambhajinagar", "latur",
    "parbhani", "hingoli", "solapur", "kolhapur", "satara", "sangli",
    "beed", "osmanabad", "dharashiv", "jalna", "akola", "amravati",
    "yavatmal", "wardha", "chandrapur", "ahmednagar", "ahilyanagar",
    "dhule", "jalgaon", "ratnagiri", "sindhudurg", "raigad", "palghar",
    "hyderabad", "bengaluru", "bangalore", "delhi", "new delhi", "chennai",
    "kolkata", "ahmedabad", "surat", "indore", "bhopal", "jaipur",
    "nizamabad", "adilabad", "bidar", "gulbarga", "kalaburagi",
    "पुणे", "मुंबई", "नागपूर", "नाशिक", "लातूर", "परभणी", "हिंगोली",
    "औरंगाबाद", "छत्रपती संभाजीनगर", "हैदराबाद", "दिल्ली",
})


def resolve_taluka_query(query: str, catalog: IntakeCatalog | None = None) -> dict:
    catalog = catalog or load_intake_catalog()
    raw = (query or "").strip()
    matched = scan_taluka(raw, allowed=list(catalog.talukas))
    if matched:
        return {
            "status": "MATCHED",
            "taluka_id": catalog.taluka_id(matched),
            "canonical_name": matched,
            "suggestions": [],
        }
    lowered = raw.lower()
    for outside in OUT_OF_DISTRICT_PLACES:
        if outside in lowered:
            return {
                "status": "OUT_OF_DISTRICT",
                "taluka_id": None,
                "canonical_name": None,
                "matched_outside_place": raw,
                "coverage": "Nanded district talukas T001-T016 only",
                "suggested_portals": [
                    "Aaple Sarkar Grievance Portal (grievances.maharashtra.gov.in)",
                    "Local Municipal Corporation grievance portal",
                    "CPGRAMS (pgportal.gov.in)",
                ],
            }
    suggestions = [
        {"taluka_id": tid, "canonical_name": name}
        for name, tid in catalog.talukas.items()
        if lowered and (lowered in name.lower() or name.lower() in lowered)
    ][:5]
    if suggestions:
        return {
            "status": "AMBIGUOUS",
            "taluka_id": None,
            "canonical_name": None,
            "suggestions": suggestions,
        }
    return {
        "status": "NOT_FOUND",
        "taluka_id": None,
        "canonical_name": None,
        "suggestions": [
            {"taluka_id": tid, "canonical_name": name}
            for name, tid in list(catalog.talukas.items())[:5]
        ],
        "coverage": "Nanded district talukas T001-T016 only",
    }


__all__ = [
    "CatalogCategory",
    "IntakeCatalog",
    "load_intake_catalog",
    "resolve_taluka_query",
]
