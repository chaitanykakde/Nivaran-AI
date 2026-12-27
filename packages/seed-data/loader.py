"""Hot-swap, FK-safe seed loader for Nivaran AI Part 1 master data.

Pure standard-library (csv, pathlib, dataclasses, datetime). Offline parsing and
validation live here; `seed.py` performs the idempotent Postgres upserts.

Responsibilities
----------------
* Parse department_directory, grievance_category_master, mock_grievance_history CSVs.
* Default to packages/seed-data/fixtures/, with SEED_DATA_DIR / --csv-dir override.
* Validate code format/ranges (C001..C030, D001..D020) and required columns.
* Validate FK integrity: every category's responsible_department_id exists.
* D020 fallback: unknown/missing department ids resolve to 'D020'.
* Preserve sensitive, identity_hiding, and auto_resolution_allowed flags.
"""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

FALLBACK_DEPARTMENT_CODE = "D020"
DEPT_CODE_RE = re.compile(r"^D0(?:0[1-9]|1[0-9]|20)$")          # D001..D020
CATEGORY_CODE_RE = re.compile(r"^C0(?:0[1-9]|[12][0-9]|30)$")   # C001..C030
VALID_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
PROTECTED_CATEGORY_IDS = ("C010", "C017", "C018", "C026", "C030")

DEPARTMENT_REQUIRED_COLS = (
    "department_id", "department_name", "service_scope", "jurisdiction_type",
    "jurisdiction_mapping", "contact_email_demo", "contact_channel",
    "mock_webhook_id", "is_real_contact",
)
CATEGORY_REQUIRED_COLS = (
    "category_id", "category", "subcategory", "responsible_department_id",
    "responsible_department", "default_assignee", "sla_days", "sensitive",
    "identity_hiding", "default_priority", "auto_resolution_allowed",
)
HISTORY_REQUIRED_COLS = (
    "grievance_id", "complaint_text", "category_id", "category", "subcategory",
    "department_id", "broad_location_taluka", "broad_location_locality",
    "submission_date", "status", "priority", "sla_days", "sensitive",
    "identity_hiding", "resolution_actor", "ai_auto_closed", "data_origin",
)

_BASE_DIR = Path(__file__).resolve().parent
_FIXTURES_DIR = _BASE_DIR / "fixtures"
_CSV_DIR = _BASE_DIR / "csv"

_TRUE_STRINGS = {"true", "t", "1", "yes", "y"}
_FALSE_STRINGS = {"false", "f", "0", "no", "n"}


def default_csv_dir() -> Path:
    """Resolve the CSV directory: SEED_DATA_DIR, else fixtures/, else csv/."""
    override = (os.environ.get("SEED_DATA_DIR") or "").strip()
    if override:
        return Path(override)
    if (_FIXTURES_DIR / "department_directory.csv").exists():
        return _FIXTURES_DIR
    return _CSV_DIR


def _to_bool(raw: str) -> bool:
    v = (raw or "").strip().lower()
    if v in _TRUE_STRINGS:
        return True
    if v in _FALSE_STRINGS:
        return False
    raise ValueError(f"not a boolean: {raw!r}")


def _empty_to_none(raw: str | None) -> str | None:
    value = (raw or "").strip()
    return value or None


@dataclass(frozen=True)
class Department:
    department_id: str
    department_name: str
    service_scope: str
    jurisdiction_type: str
    jurisdiction_mapping: str
    contact_email_demo: str
    contact_channel: str
    mock_webhook_id: str
    is_real_contact: bool
    notes: str = ""


@dataclass(frozen=True)
class Category:
    category_id: str
    category: str
    subcategory: str
    responsible_department_id: str
    responsible_department: str
    default_assignee: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    default_priority: str
    auto_resolution_allowed: bool
    policy_note: str = ""


@dataclass(frozen=True)
class HistoryRow:
    grievance_id: str
    complaint_text: str
    category_id: str
    category: str
    subcategory: str
    department_id: str
    broad_location_taluka: str
    broad_location_locality: str
    submission_date: str
    resolution_date: str | None
    status: str
    resolution_text: str | None
    citizen_feedback: str | None
    priority: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    resolution_actor: str
    ai_auto_closed: bool
    data_origin: str

    @property
    def submitted_at(self) -> str:
        """Backward-compatible alias for older callers."""
        return self.submission_date


@dataclass
class ValidationReport:
    department_count: int = 0
    category_count: int = 0
    history_count: int = 0
    taluka_count: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def render(self) -> str:
        lines = [
            "Nivaran AI seed-data validation report",
            "=" * 40,
            f"departments : {self.department_count}",
            f"categories  : {self.category_count}",
            f"history rows: {self.history_count}",
            f"talukas     : {self.taluka_count}",
            f"status      : {'OK' if self.ok else 'FAILED'}",
            f"errors      : {len(self.errors)}",
            f"warnings    : {len(self.warnings)}",
        ]
        for e in self.errors:
            lines.append(f"  [ERROR]   {e}")
        for w in self.warnings:
            lines.append(f"  [WARNING] {w}")
        return "\n".join(lines)


def _read_rows(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with Path(path).open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        header = [h.strip() for h in (reader.fieldnames or [])]
        rows = [{(k or "").strip(): (v or "") for k, v in r.items()} for r in reader]
    return rows, header


def _check_required(header: list[str], required: tuple[str, ...], label: str,
                    errors: list[str]) -> None:
    missing = [c for c in required if c not in header]
    if missing:
        errors.append(f"{label}: missing required columns: {', '.join(missing)}")


def load_departments(path: Path | str | None = None) -> dict[str, Department]:
    csv_path = Path(path) if path else default_csv_dir() / "department_directory.csv"
    rows, header = _read_rows(csv_path)
    errors: list[str] = []
    _check_required(header, DEPARTMENT_REQUIRED_COLS, "department_directory", errors)
    if errors:
        raise ValueError("; ".join(errors))
    out: dict[str, Department] = {}
    for r in rows:
        dept_id = r["department_id"].strip()
        out[dept_id] = Department(
            department_id=dept_id,
            department_name=r["department_name"].strip(),
            service_scope=r["service_scope"].strip(),
            jurisdiction_type=r["jurisdiction_type"].strip(),
            jurisdiction_mapping=r["jurisdiction_mapping"].strip(),
            contact_email_demo=r["contact_email_demo"].strip(),
            contact_channel=r["contact_channel"].strip(),
            mock_webhook_id=r["mock_webhook_id"].strip(),
            is_real_contact=_to_bool(r["is_real_contact"]),
            notes=(r.get("notes") or "").strip(),
        )
    return out


def load_categories(path: Path | str | None = None) -> dict[str, Category]:
    csv_path = Path(path) if path else default_csv_dir() / "grievance_category_master.csv"
    rows, header = _read_rows(csv_path)
    errors: list[str] = []
    _check_required(header, CATEGORY_REQUIRED_COLS, "grievance_category_master", errors)
    if errors:
        raise ValueError("; ".join(errors))
    out: dict[str, Category] = {}
    for r in rows:
        cat_id = r["category_id"].strip()
        out[cat_id] = Category(
            category_id=cat_id,
            category=r["category"].strip(),
            subcategory=r["subcategory"].strip(),
            responsible_department_id=r["responsible_department_id"].strip(),
            responsible_department=r["responsible_department"].strip(),
            default_assignee=r["default_assignee"].strip(),
            sla_days=int(r["sla_days"]),
            sensitive=_to_bool(r["sensitive"]),
            identity_hiding=_to_bool(r["identity_hiding"]),
            default_priority=r["default_priority"].strip().upper(),
            auto_resolution_allowed=_to_bool(r["auto_resolution_allowed"]),
            policy_note=(r.get("policy_note") or "").strip(),
        )
    return out


def load_history(path: Path | str | None = None) -> list[HistoryRow]:
    csv_path = Path(path) if path else default_csv_dir() / "mock_grievance_history.csv"
    rows, header = _read_rows(csv_path)
    errors: list[str] = []
    _check_required(header, HISTORY_REQUIRED_COLS, "mock_grievance_history", errors)
    if errors:
        raise ValueError("; ".join(errors))
    history: list[HistoryRow] = []
    for r in rows:
        history.append(
            HistoryRow(
                grievance_id=r["grievance_id"].strip(),
                complaint_text=r["complaint_text"].strip(),
                category_id=r["category_id"].strip(),
                category=r["category"].strip(),
                subcategory=r["subcategory"].strip(),
                department_id=r["department_id"].strip(),
                broad_location_taluka=r["broad_location_taluka"].strip(),
                broad_location_locality=r["broad_location_locality"].strip(),
                submission_date=r["submission_date"].strip(),
                resolution_date=_empty_to_none(r.get("resolution_date")),
                status=r["status"].strip(),
                resolution_text=_empty_to_none(r.get("resolution_text")),
                citizen_feedback=_empty_to_none(r.get("citizen_feedback")),
                priority=r["priority"].strip().upper(),
                sla_days=int(r["sla_days"]),
                sensitive=_to_bool(r["sensitive"]),
                identity_hiding=_to_bool(r["identity_hiding"]),
                resolution_actor=r["resolution_actor"].strip(),
                ai_auto_closed=_to_bool(r["ai_auto_closed"]),
                data_origin=r["data_origin"].strip(),
            )
        )
    return history


def resolve_department(dept_id: str | None, known: dict[str, Department] | set[str]) -> str:
    valid = known.keys() if isinstance(known, dict) else known
    if dept_id and dept_id in valid:
        return dept_id
    return FALLBACK_DEPARTMENT_CODE


def is_expired_draft(status: str, expires_at: datetime, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    return status != "SUBMITTED" and expires_at < now


def validate_all(base_dir: Path | str | None = None) -> ValidationReport:
    base = Path(base_dir) if base_dir else default_csv_dir()
    report = ValidationReport()

    departments = load_departments(base / "department_directory.csv")
    categories = load_categories(base / "grievance_category_master.csv")
    history = load_history(base / "mock_grievance_history.csv")

    report.department_count = len(departments)
    report.category_count = len(categories)
    report.history_count = len(history)
    report.taluka_count = len({h.broad_location_taluka for h in history if h.broad_location_taluka})

    for dept in departments.values():
        if not DEPT_CODE_RE.match(dept.department_id):
            report.errors.append(f"department id out of range/format: {dept.department_id}")
        if dept.is_real_contact:
            report.errors.append(
                f"{dept.department_id}: is_real_contact must stay False for synthetic fixtures")
    if FALLBACK_DEPARTMENT_CODE not in departments:
        report.errors.append(
            f"fallback department {FALLBACK_DEPARTMENT_CODE} missing from directory")

    for cat in categories.values():
        if not CATEGORY_CODE_RE.match(cat.category_id):
            report.errors.append(f"category id out of range/format: {cat.category_id}")
        resolved = resolve_department(cat.responsible_department_id, departments)
        if cat.responsible_department_id not in departments:
            report.warnings.append(
                f"{cat.category_id}: responsible_department_id "
                f"{cat.responsible_department_id!r} unknown -> fallback {resolved}")
        if cat.default_priority not in VALID_PRIORITIES:
            report.errors.append(
                f"{cat.category_id}: invalid default_priority {cat.default_priority!r}")
        if cat.sla_days <= 0:
            report.errors.append(f"{cat.category_id}: sla_days must be > 0")

    for cat_id in PROTECTED_CATEGORY_IDS:
        cat = categories.get(cat_id)
        if cat is None:
            report.errors.append(f"protected category {cat_id} missing from catalog")
            continue
        if not cat.sensitive or not cat.identity_hiding or cat.auto_resolution_allowed:
            report.errors.append(
                f"{cat_id}: expected sensitive=True, identity_hiding=True, "
                f"auto_resolution_allowed=False")

    for h in history:
        if h.category_id not in categories:
            report.errors.append(
                f"{h.grievance_id}: category_id {h.category_id} not in category_master")
        resolved = resolve_department(h.department_id, departments)
        if resolved != h.department_id:
            report.warnings.append(
                f"{h.grievance_id}: department_id {h.department_id!r} unknown -> "
                f"routed to fallback {FALLBACK_DEPARTMENT_CODE}")
        if h.priority not in VALID_PRIORITIES:
            report.errors.append(
                f"{h.grievance_id}: invalid priority {h.priority!r}")
        if h.sla_days <= 0:
            report.errors.append(f"{h.grievance_id}: sla_days must be > 0")

    return report


def main() -> int:
    report = validate_all()
    print(report.render())
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
