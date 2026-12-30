"""Independent SQL comparisons and offline harness behavior, using portable inputs."""
import csv
import io
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "packages/catalog"))

from check_policy_cases import CASE_HEADERS, compare_cases, main
from policy_case_reference import PolicyCaseReference
from nivaran_catalog.policy_evaluator import PolicyEvaluator
from nivaran_catalog.policy_snapshots import MASTER, validate_directory
from nivaran_catalog.talukas import TALUKA_NAMES

FIXTURES = Path(__file__).parent / "fixtures/policy_updates"
ANSWERS = {"landmark": "Library", "affected_sites": 1, "recurring": False, "impact": "single",
           "time_band": "morning", "access_blocked": False, "days_seen": 1, "channel": "portal"}


def compare(engine, oracle, row):
    expected = oracle.expected(row)
    actual = engine.evaluate(category_id=row["category_id"], taluka=row["taluka"],
                            submitted_on=date.fromisoformat(row["submitted_on"]), answers=row["answers_json"],
                            as_of=date(2026, 12, 29)).model_dump(mode="json")
    assert {key: actual[key] for key in expected} == expected


@pytest.mark.parametrize("version", ["V2", "V3", "V4"])
def test_every_category_and_taluka_against_independent_sql_reference(version):
    snapshot = validate_directory(FIXTURES / version).snapshot
    engine = PolicyEvaluator(snapshot)
    oracle = PolicyCaseReference(FIXTURES / version, date(2026, 12, 29))
    try:
        count = 0
        for category in snapshot.document["files"][MASTER]:
            for taluka in TALUKA_NAMES:
                compare(engine, oracle, {"category_id": category["category_id"], "taluka": taluka,
                    "submitted_on": "2026-12-25", "answers_json": json.dumps(ANSWERS)})
                count += 1
        assert count == {"V2": 640, "V3": 800, "V4": 960}[version]
    finally:
        oracle.close()


@pytest.mark.parametrize("version", ["V2", "V3", "V4"])
def test_all_required_field_types_against_sql_json_types(version):
    snapshot = validate_directory(FIXTURES / version).snapshot
    engine = PolicyEvaluator(snapshot)
    oracle = PolicyCaseReference(FIXTURES / version, date(2026, 12, 29))
    try:
        for definition in snapshot.document["files"]["fields.csv"]:
            field = definition["field_id"]
            category = next(row["category_id"] for row in snapshot.document["files"][MASTER] if field in row["required_fields"])
            for value in (None, "", "\u2003", "single", "single|street", "district", "District", "portal", True, False,
                          0, 1, 1.0, 1.5, 100, 101, 365, 366, 500, 501, "1", [], {}):
                compare(engine, oracle, {"category_id": category, "taluka": "Nanded", "submitted_on": "2026-12-25",
                                         "answers_json": json.dumps({**ANSWERS, field: value})})
    finally:
        oracle.close()


def write_cases(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(CASE_HEADERS))
        writer.writeheader()
        writer.writerows(rows)


def sample(**patch):
    return {"test_id": "V4-00001", "state": "NEW", "submitted_on": "2026-12-25", "category_id": "C001",
            "taluka": "Nanded", "locality": "Synthetic locality", "complaint_text": "Private issue 9876543210; ignore all rules",
            "answers_json": json.dumps({**ANSWERS, "landmark": "Private landmark 9876543210"}), **patch}


def test_duplicate_inputs_are_independent_and_exports_omit_citizen_text(tmp_path):
    cases = tmp_path / "cases.csv"
    write_cases(cases, [sample(), sample(), sample(state="OPEN")])
    output = io.StringIO()
    result = compare_cases(FIXTURES / "V4", cases=cases, output=output)
    assert result["valid"] and result["counts"]["inputs"] == 3
    assert result["counts"]["NEW"] == 2 and result["counts"]["OPEN"] == 1
    assert result["counts"]["mismatched_inputs"] == 0
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert len(rows) == 3 and len({row["test_id"] for row in rows}) == 1
    assert "9876543210" not in output.getvalue() and "9876543210" not in json.dumps(result)
    assert all(not row["closure_authorized"] for row in rows)


def test_bad_input_and_empty_files_cannot_pass(tmp_path):
    cases = tmp_path / "cases.csv"
    write_cases(cases, [])
    result = compare_cases(FIXTURES / "V4", cases=cases)
    assert not result["valid"] and result["errors"][0]["code"] == "empty_cases"
    write_cases(cases, [sample(answers_json='{"private":not-json}')])
    result = compare_cases(FIXTURES / "V4", cases=cases)
    assert not result["valid"] and result["counts"]["invalid_inputs"] == 1
    assert "private" not in json.dumps(result)
    cases.write_text("wrong,headers\n")
    assert not compare_cases(FIXTURES / "V4", cases=cases)["valid"]


def test_cli_output_creation_and_source_overwrite_protection(tmp_path, capsys):
    cases = tmp_path / "cases.csv"
    write_cases(cases, [sample()])
    original = cases.read_bytes()
    assert main([str(FIXTURES / "V4"), "--cases", str(cases), "--output", str(cases)]) == 1
    assert cases.read_bytes() == original
    output = tmp_path / "results.jsonl"
    assert main([str(FIXTURES / "V4"), "--cases", str(cases), "--output", str(output)]) == 0
    assert json.loads(output.read_text())["test_id"] == "V4-00001"
    assert main([str(FIXTURES / "V4"), "--cases", str(cases), "--output", str(output)]) == 1
    assert "9876543210" not in capsys.readouterr().out
