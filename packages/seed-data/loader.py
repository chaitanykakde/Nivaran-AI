"""Hot-swap, FK-safe seed loader for Nivaran AI Part 1 master data.

Pure standard-library (csv, pathlib, dataclasses, datetime). NO live DB connection:
this module parses and validates the shipped CSVs fully offline so teammates can verify
referential integrity before any `docker-entrypoint-initdb` / COPY step.

Responsibilities
----------------
* Parse department_directory, grievance_category_master, mock_grievance_history CSVs.
* Validate code format/ranges (C001..C030, D001..D020) and required columns.
* Validate FK integrity: every category's responsible_department_id exists.
* D020 fallback: unknown/missing department ids resolve to 'D020' (collected as a
  warning) instead of raising -- this is the hot-swap safety behaviour.
* Verify mock_grievance_history parity: every referenced category/department resolves
  (via fallback) without breaking FKs.

Run `python loader.py` (or `python -m loader`) for a printed validation report.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# --- Canonical constants (kept in lockstep with nivaran_contracts enums / CLAUDE.md) ---
FALLBACK_DEPARTMENT_CODE = "D020"
DEPT_CODE_RE = re.compile(r"^D0(?:0[1-9]|1[0-9]|20)$")          # D001..D020
CATEGORY_CODE_RE = re.compile(r"^C0(?:0[1-9]|[12][0-9]|30)$")   # C001..C030
VALID_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}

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
    "grievance_id", "category_id", "department_id", "broad_location_taluka",
    "priority", "status", "submitted_at",
)

# Default CSV locations relative to this file.
_BASE_DIR = Path(__file__).resolve().parent
_CSV_DIR = _BASE_DIR / "csv"
DEPARTMENTS_CSV = _CSV_DIR / "department_directory.csv"
CATEGORIES_CSV = _CSV_DIR / "grievance_category_master.csv"
HISTORY_CSV = _CSV_DIR / "mock_grievance_history.csv"

_TRUE_STRINGS = {"true", "t", "1", "yes", "y"}
_FALSE_STRINGS = {"false", "f", "0", "no", "n"}


def _to_bool(raw: str) -> bool:
    """Parse a CSV boolean cell deterministically; raise on anything unexpected."""
    v = (raw or "").strip().lower()
    if v in _TRUE_STRINGS:
        return True
    if v in _FALSE_STRINGS:
        return False
    raise ValueError(f"not a boolean: {raw!r}")


# --------------------------------------------------------------------------- #
# Dataclasses
# --------------------------------------------------------------------------- #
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
    category_id: str
    department_id: str
    broad_location_taluka: str
    priority: str
    status: str
    submitted_at: str


@dataclass
class ValidationReport:
    """Aggregated outcome of validate_all()."""
    department_count: int = 0
    category_count: int = 0
    history_count: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when there are no hard errors (warnings are non-fatal/hot-swap)."""
        return not self.errors

    def render(self) -> str:
        lines = [
            "Nivaran AI seed-data validation report",
            "=" * 40,
            f"departments : {self.department_count}",
            f"categories  : {self.category_count}",
            f"history rows: {self.history_count}",
            f"status      : {'OK' if self.ok else 'FAILED'}",
            f"errors      : {len(self.errors)}",
            f"warnings    : {len(self.warnings)}",
        ]
        for e in self.errors:
            lines.append(f"  [ERROR]   {e}")
        for w in self.warnings:
            lines.append(f"  [WARNING] {w}")
        return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
def _read_rows(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    """Read a CSV into dict rows; return (rows, header)."""
    with Path(path).open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        rows = [dict(r) for r in reader]
    return rows, header


def _check_required(header: list[str], required: tuple[str, ...], label: str,
                    errors: list[str]) -> None:
    missing = [c for c in required if c not in header]
    if missing:
        errors.append(f"{label}: missing required columns: {', '.join(missing)}")


def load_departments(path: Path | str = DEPARTMENTS_CSV) -> dict[str, Department]:
    """Parse department_directory.csv into {department_id: Department}."""
    rows, header = _read_rows(Path(path))
    errors: list[str] = []
    _check_required(header, DEPARTMENT_REQUIRED_COLS, "department_directory", errors)
    if errors:
        raise ValueError("; ".join(errors))
    out: dict[str, Department] = {}
    for r in rows:
        out[r["department_id"].strip()] = Department(
            department_id=r["department_id"].strip(),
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


def load_categories(path: Path | str = CATEGORIES_CSV) -> dict[str, Category]:
    """Parse grievance_category_master.csv into {category_id: Category}."""
    rows, header = _read_rows(Path(path))
    errors: list[str] = []
    _check_required(header, CATEGORY_REQUIRED_COLS, "grievance_category_master", errors)
    if errors:
        raise ValueError("; ".join(errors))
    out: dict[str, Category] = {}
    for r in rows:
        out[r["category_id"].strip()] = Category(
            category_id=r["category_id"].strip(),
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


def load_history(path: Path | str = HISTORY_CSV) -> list[HistoryRow]:
    """Parse mock_grievance_history.csv into a list of HistoryRow."""
    rows, header = _read_rows(Path(path))
    errors: list[str] = []
    _check_required(header, HISTORY_REQUIRED_COLS, "mock_grievance_history", errors)
    if errors:
        raise ValueError("; ".join(errors))
    return [
        HistoryRow(
            grievance_id=r["grievance_id"].strip(),
            category_id=r["category_id"].strip(),
            department_id=r["department_id"].strip(),
            broad_location_taluka=r["broad_location_taluka"].strip(),
            priority=r["priority"].strip().upper(),
            status=r["status"].strip().upper(),
            submitted_at=r["submitted_at"].strip(),
        )
        for r in rows
    ]


# --------------------------------------------------------------------------- #
# Hot-swap resolution + TTL helper
# --------------------------------------------------------------------------- #
def resolve_department(dept_id: str | None, known: dict[str, Department] | set[str]) -> str:
    """Return dept_id if it is a known department, else the D020 fallback.

    `known` may be the department dict (keys are ids) or a set of valid ids.
    Never raises -- this is the hot-swap safety valve so an unknown/missing routing
    target degrades to D020 instead of breaking a foreign key.
    """
    valid = known.keys() if isinstance(known, dict) else known
    if dept_id and dept_id in valid:
        return dept_id
    return FALLBACK_DEPARTMENT_CODE


def is_expired_draft(status: str, expires_at: datetime, now: datetime | None = None) -> bool:
    """Pure predicate mirroring sql/99-ttl_cleanup.sql.

    A draft is swept when its status is NOT 'SUBMITTED' and it is past expiry.
    Submitted drafts are retained regardless of expiry.
    """
    now = now or datetime.now(timezone.utc)
    return status != "SUBMITTED" and expires_at < now


# --------------------------------------------------------------------------- #
# Full validation
# --------------------------------------------------------------------------- #
def validate_all(base_dir: Path | str = _CSV_DIR) -> ValidationReport:
    """Validate the three CSVs offline and return a ValidationReport.

    Checks: required columns, code format/ranges, FK integrity (categories ->
    departments), priority/sla sanity, and mock-history parity via D020 fallback.
    FK/parity misses on history are warnings (resolved to D020), not errors.
    """
    base = Path(base_dir)
    report = ValidationReport()

    departments = load_departments(base / "department_directory.csv")
    categories = load_categories(base / "grievance_category_master.csv")
    history = load_history(base / "mock_grievance_history.csv")

    report.department_count = len(departments)
    report.category_count = len(categories)
    report.history_count = len(history)

    # --- department code format / fallback presence ---
    for dept_id in departments:
        if not DEPT_CODE_RE.match(dept_id):
            report.errors.append(f"department id out of range/format: {dept_id}")
    if FALLBACK_DEPARTMENT_CODE not in departments:
        report.errors.append(
            f"fallback department {FALLBACK_DEPARTMENT_CODE} missing from directory")

    # --- category checks: code format, FK, priority, sla ---
    for cat in categories.values():
        if not CATEGORY_CODE_RE.match(cat.category_id):
            report.errors.append(f"category id out of range/format: {cat.category_id}")
        if cat.responsible_department_id not in departments:
            report.errors.append(
                f"{cat.category_id}: responsible_department_id "
                f"{cat.responsible_department_id} not in department_directory (FK break)")
        if cat.default_priority not in VALID_PRIORITIES:
            report.errors.append(
                f"{cat.category_id}: invalid default_priority {cat.default_priority!r}")
        if cat.sla_days <= 0:
            report.errors.append(f"{cat.category_id}: sla_days must be > 0")

    # --- mock history parity: resolve via fallback, warn on misses ---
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

    return report


def main() -> int:
    report = validate_all()
    print(report.render())
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
