"""Strict, side-effect-free validation of complete HackFusion policy snapshots.

Only configuration is read. Test cases and grievance history are never imported.
Errors identify configuration locations without echoing arbitrary uploaded values.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Mapping

from pydantic import ValidationError

from nivaran_contracts.policy import PolicyCodeSet, PolicyFieldDefinition
from .locks import LOCKED_CATEGORY_IDS
from .talukas import TALUKA_NAMES

DIRECTORY = "department_directory.csv"
MASTER = "grievance_category_master.csv"
LOCAL = "local_rules.csv"
FIELDS = "fields.csv"
CONFIG_FILES = (DIRECTORY, MASTER, LOCAL, FIELDS)
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ISSUES = 100
HEADERS = {
    DIRECTORY: "department_id department_name service_scope jurisdiction_type jurisdiction_mapping contact_email_demo contact_channel mock_webhook_id is_real_contact notes".split(),
    MASTER: "category_id category subcategory responsible_department_id responsible_department default_assignee sla_days sensitive identity_hiding default_priority auto_resolution_allowed policy_note".split(),
    LOCAL: "category_id taluka department_id sla_days require_review".split(),
    FIELDS: "field_id prompt type constraint".split(),
}
VERSION_COUNTS = {"V2": (40, 160, 4), "V3": (50, 200, 6), "V4": (60, 240, 8)}
VERSION_PATTERN = r"^V(?:[2-9]|[1-9][0-9]{1,5})$"


def next_policy_version(active: str | None) -> str:
    return f"V{int(active[1:]) + 1}" if active else "V2"


ROW_KEYS = {
    DIRECTORY: ("department_id",), MASTER: ("category_id",),
    LOCAL: ("category_id", "taluka"), FIELDS: ("field_id",),
}


@dataclass(frozen=True)
class PolicyIssue:
    file: str
    row: int | None
    field: str | None
    code: str
    message: str


@dataclass(frozen=True)
class ValidatedSnapshot:
    version: str
    canonical_json: str

    @property
    def checksum(self) -> str:
        return sha256(self.canonical_json.encode("utf-8")).hexdigest()

    @property
    def document(self) -> dict:
        # A caller gets a copy; it cannot modify the validated snapshot.
        return json.loads(self.canonical_json)

    @property
    def counts(self) -> dict[str, int]:
        return {name: len(rows) for name, rows in self.document["files"].items()}


@dataclass(frozen=True)
class SnapshotValidation:
    version: str
    snapshot: ValidatedSnapshot | None
    issues: tuple[PolicyIssue, ...]

    @property
    def valid(self) -> bool:
        return self.snapshot is not None and not self.issues

    def errors(self) -> list[dict]:
        return [asdict(issue) for issue in self.issues]


def validate_snapshot(version: str, files: Mapping[str, bytes]) -> SnapshotValidation:
    issues: list[PolicyIssue] = []

    def error(file, row, field, code, message):
        if len(issues) < MAX_ISSUES:
            issues.append(PolicyIssue(file, row, field, code, message))

    if not isinstance(version, str) or not re.fullmatch(VERSION_PATTERN, version):
        error("snapshot", None, "version", "unsupported_version", "Use a policy version from V2 onward.")
        return SnapshotValidation(version, None, tuple(issues))
    for name in CONFIG_FILES:
        if name not in files:
            error(name, None, None, "missing_file", "The complete snapshot needs this file.")
    if set(files) - set(CONFIG_FILES):
        error("snapshot", None, None, "unexpected_file", "Upload only the four configuration files; test cases and history are not policy.")

    parsed: dict[str, list[tuple[int, dict]]] = {}
    for name in CONFIG_FILES:
        if name not in files:
            continue
        content = files[name]
        if not isinstance(content, bytes) or not content or len(content) > MAX_FILE_BYTES:
            error(name, None, None, "file_size", "Select a nonempty configuration file up to 2 MB.")
            continue
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            error(name, None, None, "encoding", "Use UTF-8 CSV, optionally with a BOM.")
            continue
        if "\0" in text:
            error(name, None, None, "encoding", "NUL characters are not valid configuration text.")
            continue
        expected = list(HEADERS[name])
        if name == MASTER:
            expected += ["required_fields"]
            if version != "V2":
                expected += ["evidence_mode"]
            if version not in {"V2", "V3"}:
                expected += ["escalation_hours"]
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        rows = []
        try:
            header = next(reader, [])
            if len(set(header)) != len(header) or set(header) != set(expected):
                error(name, 1, None, "header", "Use each required version-specific header exactly once, with no extra columns.")
                continue
            for cells in reader:
                line = reader.line_num
                if len(rows) >= 2048:
                    error(name, line, None, "row_limit", "Configuration contains too many rows.")
                    break
                if len(cells) != len(header):
                    error(name, line, None, "row_width", "Row must contain exactly the declared columns.")
                    continue
                if any(len(cell) > 8192 for cell in cells):
                    error(name, line, None, "cell_size", "Configuration cells must not exceed 8192 characters.")
                    continue
                rows.append((line, dict(zip(header, cells))))
        except csv.Error:
            error(name, reader.line_num, None, "csv", "Malformed CSV quoting or field size.")
        parsed[name] = rows

    if len(parsed) != 4:
        return SnapshotValidation(version, None, tuple(issues))

    def boolean(name, line, row, field):
        value = row[field]
        if value not in {"True", "False"}:
            error(name, line, field, "boolean", "CSV booleans must be exactly True or False.")
            return None
        return value == "True"

    def positive(name, line, field, value):
        if not re.fullmatch(r"[1-9][0-9]{0,8}", value):
            error(name, line, field, "positive_integer", "Use a positive whole number of at most nine digits.")
            return None
        return int(value)

    def unique(name, key_fields):
        seen = set()
        result = []
        for line, row in parsed[name]:
            key = tuple(row[field] for field in key_fields)
            if key in seen:
                error(name, line, "|".join(key_fields), "duplicate_key", "Duplicate configuration key.")
            seen.add(key)
            result.append((line, row))
        return result

    codes = PolicyCodeSet.for_version(version if version in VERSION_COUNTS else "V4")
    department_rows = unique(DIRECTORY, ["department_id"])
    category_rows = unique(MASTER, ["category_id"])
    field_rows = unique(FIELDS, ["field_id"])
    local_rows = unique(LOCAL, ["category_id", "taluka"])
    departments = {r["department_id"] for _, r in department_rows}
    categories = {r["category_id"] for _, r in category_rows}
    fields = {r["field_id"] for _, r in field_rows}
    if departments != codes.department_ids:
        error(DIRECTORY, None, "department_id", "id_set", "The snapshot must contain exactly D001 through D028.")
    if categories != codes.category_ids:
        error(MASTER, None, "category_id", "id_set", "The snapshot must contain the complete category ID set for its version.")
    if version in VERSION_COUNTS:
        count_categories, count_local, count_fields = VERSION_COUNTS[version]
        for name, expected in ((DIRECTORY, 28), (MASTER, count_categories), (LOCAL, count_local), (FIELDS, count_fields)):
            if len(parsed[name]) != expected:
                error(name, None, None, "row_count", "The row count does not match this complete version snapshot.")

    normalized = {name: [] for name in CONFIG_FILES}
    department_names = {r["department_id"]: r["department_name"] for _, r in department_rows}
    for line, row in department_rows:
        converted = dict(row)
        converted["is_real_contact"] = boolean(DIRECTORY, line, row, "is_real_contact")
        if converted["is_real_contact"] is not False:
            error(DIRECTORY, line, "is_real_contact", "mock_only", "Only fictional department contacts are permitted.")
        if (not row["contact_email_demo"].endswith("@example.invalid")
                or row["mock_webhook_id"] != "MOCK-WEBHOOK-" + row["department_id"]
                or row["contact_channel"] != "Mock email + mock webhook"):
            error(DIRECTORY, line, "mock_webhook_id", "mock_only", "Use the supplied mock contact and webhook conventions only.")
        for field in HEADERS[DIRECTORY]:
            if not row[field].strip():
                error(DIRECTORY, line, field, "required", "Department values must be nonempty.")
        normalized[DIRECTORY].append(converted)

    for line, row in field_rows:
        try:
            normalized[FIELDS].append(PolicyFieldDefinition.model_validate(row).model_dump(mode="json"))
        except ValidationError:
            error(FIELDS, line, None, "field_definition", "Use a canonical field ID, nonempty prompt, supported type and valid constraint.")

    for line, row in category_rows:
        converted = dict(row)
        for field in ("sensitive", "identity_hiding", "auto_resolution_allowed"):
            converted[field] = boolean(MASTER, line, row, field)
        converted["sla_days"] = positive(MASTER, line, "sla_days", row["sla_days"])
        required = row["required_fields"].split("|") if row["required_fields"] else []
        if len(set(required)) != len(required):
            error(MASTER, line, "required_fields", "duplicate_field", "Required fields must be unique.")
        if any(field not in fields for field in required):
            error(MASTER, line, "required_fields", "unknown_field", "Required field is not defined in fields.csv.")
        converted["required_fields"] = required
        if row["responsible_department_id"] not in departments:
            error(MASTER, line, "responsible_department_id", "unknown_department", "Department reference is not in this snapshot.")
        elif row["responsible_department"] != department_names[row["responsible_department_id"]]:
            error(MASTER, line, "responsible_department", "department_name", "Department name must match its directory ID.")
        if row["default_priority"] not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            error(MASTER, line, "default_priority", "priority", "Use a supported priority value.")
        for field in ("category", "subcategory", "responsible_department", "default_assignee", "policy_note"):
            if not row[field].strip():
                error(MASTER, line, field, "required", "Category values must be nonempty.")
        if (converted["sensitive"] or converted["identity_hiding"]) and converted["auto_resolution_allowed"]:
            error(MASTER, line, "auto_resolution_allowed", "unsafe_closure", "Protected categories cannot permit auto-resolution.")
        if row["category_id"] in LOCKED_CATEGORY_IDS and (
            converted["sensitive"] is not True or converted["identity_hiding"] is not True
            or converted["auto_resolution_allowed"] is not False
        ):
            error(MASTER, line, "auto_resolution_allowed", "original_safeguard", "Original protected-category safeguards must remain enabled.")
        converted["evidence_mode"] = row.get("evidence_mode", "original")
        if converted["evidence_mode"] not in ({"original"} if version == "V2" else {"before_after", "officer_note"}):
            error(MASTER, line, "evidence_mode", "evidence_mode", "Use the evidence modes supported by this version.")
        windows = row.get("escalation_hours", "24|12").split("|")
        if len(windows) != 2:
            error(MASTER, line, "escalation_hours", "escalation_hours", "Supply exactly two positive hour windows separated by a pipe.")
            converted["escalation_hours"] = []
        else:
            converted["escalation_hours"] = [positive(MASTER, line, "escalation_hours", value) for value in windows]
        normalized[MASTER].append(converted)

    for line, row in local_rows:
        converted = dict(row)
        converted["sla_days"] = positive(LOCAL, line, "sla_days", row["sla_days"])
        converted["require_review"] = boolean(LOCAL, line, row, "require_review")
        if row["category_id"] not in categories:
            error(LOCAL, line, "category_id", "unknown_category", "Category reference is not in this snapshot.")
        if row["department_id"] not in departments:
            error(LOCAL, line, "department_id", "unknown_department", "Department reference is not in this snapshot.")
        if row["taluka"] not in TALUKA_NAMES:
            error(LOCAL, line, "taluka", "unknown_taluka", "Use an exact supported taluka name.")
        normalized[LOCAL].append(converted)

    if issues:
        return SnapshotValidation(version, None, tuple(issues))
    for name, rows in normalized.items():
        rows.sort(key=lambda row: tuple(row[key] for key in ROW_KEYS[name]))
    canonical = json.dumps({"version": version, "files": normalized}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return SnapshotValidation(version, ValidatedSnapshot(version, canonical), ())


def validate_directory(folder: Path) -> SnapshotValidation:
    """Read only the four whitelisted files; policy_cases.csv remains untouched."""
    files = {}
    for name in CONFIG_FILES:
        path = folder / name
        if path.is_file():
            with path.open("rb") as stream:
                files[name] = stream.read(MAX_FILE_BYTES + 1)
    return validate_snapshot(folder.name, files)


class InvalidStoredSnapshot(ValueError):
    """Stored configuration cannot be verified; never continue with partial rules."""


def snapshot_csv(document: dict) -> dict[str, bytes]:
    version = document["version"]
    files = {}
    for name in CONFIG_FILES:
        headers = list(HEADERS[name])
        if name == MASTER:
            headers += ["required_fields"]
            if version != "V2":
                headers += ["evidence_mode"]
            if version not in {"V2", "V3"}:
                headers += ["escalation_hours"]
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        for row in document["files"][name]:
            # Defaults added by normalization are not extra CSV columns.
            expected_keys = set(headers) | ({"evidence_mode", "escalation_hours"} if name == MASTER else set())
            if set(row) != expected_keys:
                raise ValueError
            converted = {key: row[key] for key in headers}
            for key, value in converted.items():
                if type(value) is bool:
                    converted[key] = "True" if value else "False"
                elif key in {"required_fields", "escalation_hours"}:
                    converted[key] = "|".join(str(part) for part in value)
            writer.writerow(converted)
        files[name] = stream.getvalue().encode("utf-8")
    return files


def restore_snapshot(document: dict, checksum: str) -> ValidatedSnapshot:
    """Verify registry JSON using the same complete validator as CSV imports.

    Re-encoding normalized rows avoids a second, drifting definition of valid
    snapshots. Exact normalized JSON equality also rejects coerced stored types.
    """
    try:
        version = document["version"]
        if not isinstance(version, str) or not re.fullmatch(VERSION_PATTERN, version) or set(document) != {"version", "files"}:
            raise ValueError
        if set(document["files"]) != set(CONFIG_FILES):
            raise ValueError
        files = snapshot_csv(document)
        result = validate_snapshot(version, files)
        if not result.valid:
            raise ValueError
        snapshot = result.snapshot
        canonical = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        if canonical != snapshot.canonical_json or checksum != snapshot.checksum:
            raise ValueError
        return snapshot
    except (KeyError, TypeError, ValueError, csv.Error, OverflowError, RecursionError):
        raise InvalidStoredSnapshot("Policy snapshot integrity or validation failed.") from None
