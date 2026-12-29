"""Complete supplied snapshots and negative imports, without model/DB calls."""
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivaran_catalog.policy_snapshots import (
    CONFIG_FILES, DIRECTORY, FIELDS, LOCAL, MASTER, MAX_FILE_BYTES,
    validate_directory, validate_snapshot,
)

FIXTURES = Path(__file__).parent / "fixtures" / "policy_updates"


def configuration(version="V3"):
    return {name: (FIXTURES / version / name).read_bytes() for name in CONFIG_FILES}


def change(files, name, index, **values):
    reader = csv.DictReader(io.StringIO(files[name].decode("utf-8-sig")))
    rows = list(reader)
    rows[index].update(values)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=reader.fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    files[name] = stream.getvalue().encode("utf-8-sig")
    return files


@pytest.mark.parametrize("version,counts", [("V2", (40, 160, 4)), ("V3", (50, 200, 6)), ("V4", (60, 240, 8))])
def test_supplied_snapshots_validate_and_normalize(version, counts):
    result = validate_snapshot(version, configuration(version))
    assert result.valid, result.errors()
    snapshot = result.snapshot
    assert snapshot.counts == {DIRECTORY: 28, MASTER: counts[0], LOCAL: counts[1], FIELDS: counts[2]}
    master = snapshot.document["files"][MASTER][0]
    assert master["sensitive"] is False
    assert isinstance(master["sla_days"], int)
    assert master["evidence_mode"] == ("original" if version == "V2" else "before_after")
    assert master["escalation_hours"] == ([12, 6] if version == "V4" else [24, 12])
    copy = snapshot.document
    copy["files"][MASTER].clear()
    assert len(snapshot.document["files"][MASTER]) == counts[0]


@pytest.mark.parametrize("filename,line,code", [
    ("duplicate_id.csv", 52, "duplicate_key"),
    ("unknown_department.csv", 9, "unknown_department"),
    ("unknown_field.csv", 8, "unknown_field"),
    ("unsafe_closure.csv", 18, "unsafe_closure"),
])
def test_all_supplied_invalid_masters_report_exact_location(filename, line, code):
    files = configuration()
    files[MASTER] = (FIXTURES / "invalid_V3" / filename).read_bytes()
    result = validate_snapshot("V3", files)
    assert not result.valid and result.snapshot is None
    assert any(issue.file == MASTER and issue.row == line and issue.code == code for issue in result.issues)


@pytest.mark.parametrize("name,index,patch,code", [
    (MASTER, 0, {"sla_days": "0"}, "positive_integer"),
    (MASTER, 0, {"sla_days": "-1"}, "positive_integer"),
    (MASTER, 0, {"sla_days": "1.5"}, "positive_integer"),
    (MASTER, 0, {"sensitive": "false"}, "boolean"),
    (MASTER, 0, {"required_fields": "landmark|landmark"}, "duplicate_field"),
    (MASTER, 0, {"evidence_mode": "trust_any_photo"}, "evidence_mode"),
    (MASTER, 0, {"responsible_department": "Wrong department"}, "department_name"),
    (MASTER, 9, {"sensitive": "False", "identity_hiding": "False", "auto_resolution_allowed": "True"}, "original_safeguard"),
    (LOCAL, 0, {"category_id": "C999"}, "unknown_category"),
    (LOCAL, 0, {"department_id": "D999"}, "unknown_department"),
    (LOCAL, 0, {"taluka": "nanded"}, "unknown_taluka"),
    (LOCAL, 0, {"require_review": "0"}, "boolean"),
    (LOCAL, 0, {"sla_days": "0"}, "positive_integer"),
    (FIELDS, 0, {"field_id": "bad field"}, "field_definition"),
    (FIELDS, 1, {"constraint": "500..1"}, "field_definition"),
    (FIELDS, 3, {"constraint": "single|single"}, "field_definition"),
    (FIELDS, 0, {"type": "script"}, "field_definition"),
    (DIRECTORY, 0, {"is_real_contact": "True"}, "mock_only"),
    (DIRECTORY, 0, {"mock_webhook_id": "https://real.example"}, "mock_only"),
])
def test_strict_types_references_and_safeguards(name, index, patch, code):
    result = validate_snapshot("V3", change(configuration(), name, index, **patch))
    assert not result.valid
    assert any(issue.file == name and issue.code == code for issue in result.issues)


@pytest.mark.parametrize("windows", ["12", "12|6|3", "0|6", "12|-1", "12|true", "1.5|6"])
def test_invalid_v4_escalation_windows_reject(windows):
    result = validate_snapshot("V4", change(configuration("V4"), MASTER, 0, escalation_hours=windows))
    assert not result.valid
    assert any(issue.field == "escalation_hours" for issue in result.issues)


def test_duplicate_local_keys_and_fields_reject_before_dictionary_conversion():
    files = configuration()
    first = next(csv.DictReader(io.StringIO(files[LOCAL].decode("utf-8-sig"))))
    assert any(issue.code == "duplicate_key" for issue in validate_snapshot("V3", change(files, LOCAL, 1, **first)).issues)
    assert any(issue.code == "duplicate_key" for issue in validate_snapshot("V3", change(configuration(), FIELDS, 1, field_id="landmark")).issues)


def test_version_header_and_complete_snapshot_requirements():
    files = configuration()
    assert not validate_snapshot("V2", files).valid
    assert validate_snapshot("V99", files).issues[0].code == "unsupported_version"
    del files[FIELDS]
    assert any(issue.code == "missing_file" for issue in validate_snapshot("V3", files).issues)
    files = configuration()
    files["policy_cases.csv"] = b"not policy"
    assert any(issue.code == "unexpected_file" for issue in validate_snapshot("V3", files).issues)


@pytest.mark.parametrize("body,code", [(b"", "file_size"), (b"\xff", "encoding"), (b"\x00", "encoding"),
    (b"field_id,field_id,type,constraint\n", "header"),
    (b"x" * (MAX_FILE_BYTES + 1), "file_size")])
def test_bad_encoding_headers_and_size(body, code):
    files = configuration()
    files[FIELDS] = body
    assert any(issue.code == code for issue in validate_snapshot("V3", files).issues)


def test_bad_csv_width_and_quoting_reject():
    files = configuration()
    files[FIELDS] += b"missing,columns\n"
    assert any(issue.code == "row_width" for issue in validate_snapshot("V3", files).issues)
    files = configuration()
    files[FIELDS] += b'"unterminated'
    assert any(issue.code == "csv" for issue in validate_snapshot("V3", files).issues)


def test_checksum_ignores_row_header_order_bom_and_line_endings():
    original = validate_snapshot("V3", configuration()).snapshot
    files = configuration()
    for name, body in files.items():
        reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
        rows = list(reader)
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=list(reversed(reader.fieldnames)), lineterminator="\n")
        writer.writeheader()
        writer.writerows(reversed(rows))
        files[name] = stream.getvalue().encode()
    reordered = validate_snapshot("V3", files)
    assert reordered.valid and reordered.snapshot.checksum == original.checksum


def test_directory_ignores_test_cases_and_errors_do_not_echo_cell_content(tmp_path):
    folder = tmp_path / "V3"
    folder.mkdir()
    for name, body in configuration().items():
        (folder / name).write_bytes(body)
    (folder / "policy_cases.csv").write_bytes(b"private test content must never be ingested")
    result = validate_directory(folder)
    assert result.valid and "private test content" not in result.snapshot.canonical_json
    secret = "Citizen 9876543210 private report"
    bad = validate_snapshot("V3", change(configuration(), MASTER, 0, sensitive=secret))
    assert secret not in json.dumps(bad.errors())


def test_offline_cli_reads_complete_folder_and_reports_exit_status(tmp_path):
    root = Path(__file__).resolve().parents[3]
    good = subprocess.run([sys.executable, str(root / "scripts/validate_policy_snapshot.py"), str(FIXTURES / "V4")],
                          capture_output=True, text=True, check=False)
    assert good.returncode == 0 and json.loads(good.stdout)["valid"]
    bad = subprocess.run([sys.executable, str(root / "scripts/validate_policy_snapshot.py"), str(tmp_path / "V3")],
                         capture_output=True, text=True, check=False)
    assert bad.returncode == 1 and not json.loads(bad.stdout)["valid"]
