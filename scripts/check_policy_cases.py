"""Compare independent policy inputs with the shared evaluator, entirely offline.

Only confirmed category/taluka/date/answers are assessed; complaint text is never
classified, logged or exported. Repeated inputs are kept as separate tests.
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT / "packages/contracts", ROOT / "packages/catalog"):
    sys.path.insert(0, str(folder))

from nivaran_catalog.policy_evaluator import PolicyEvaluator, PolicyInputError
from nivaran_catalog.policy_snapshots import validate_directory
from policy_case_reference import PolicyCaseReference

CASE_HEADERS = {"test_id", "state", "submitted_on", "category_id", "taluka", "locality", "complaint_text", "answers_json"}


def compare_cases(folder, *, cases=None, as_of=date(2026, 12, 29), output=None):
    validation = validate_directory(folder)
    if not validation.valid:
        return {"valid": False, "version": folder.name, "errors": validation.errors()}
    engine = PolicyEvaluator(validation.snapshot)
    oracle = PolicyCaseReference(folder, as_of)
    counts = Counter({key: 0 for key in ("inputs", "mismatched_inputs", "invalid_inputs", "NEW", "OPEN",
                                        "local_matches", "review_required", "identity_masked", "followup_required", "overdue")})
    mismatches = []
    diagnostics = []
    try:
        with (cases or folder / "policy_cases.csv").open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames is None or len(reader.fieldnames) != len(CASE_HEADERS) or set(reader.fieldnames) != CASE_HEADERS:
                return {"valid": False, "version": folder.name, "errors": [{"code": "case_headers"}]}
            for position, row in enumerate(reader, 2):
                counts["inputs"] += 1
                try:
                    if None in row or any(value is None for value in row.values()):
                        raise PolicyInputError("case_columns")
                    if row["state"] not in {"NEW", "OPEN"} or not re.fullmatch(re.escape(folder.name) + r"-[0-9]{5}", row["test_id"]):
                        raise PolicyInputError("case_identity_or_state")
                    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row["submitted_on"]):
                        raise PolicyInputError("case_date")
                    result = engine.evaluate(category_id=row["category_id"], taluka=row["taluka"],
                        submitted_on=date.fromisoformat(row["submitted_on"]), answers=row["answers_json"], as_of=as_of)
                    if result.answer_error is not None:
                        raise PolicyInputError(result.answer_error)
                    expected = oracle.expected(row)
                    actual = result.model_dump(mode="json")
                    differences = [key for key, value in expected.items() if actual[key] != value]
                    counts["mismatched_inputs"] += bool(differences)
                    if differences and len(mismatches) < 20:
                        mismatches.append({"row": position, "test_id": row["test_id"], "fields": differences})
                    counts[row["state"]] += 1
                    counts["local_matches"] += result.matched_local_rule
                    counts["review_required"] += result.requires_review
                    counts["identity_masked"] += result.mask_identity
                    counts["followup_required"] += not result.answers_complete
                    counts["overdue"] += result.overdue is True
                    if output is not None:
                        safe_result = {key: actual[key] for key in expected}
                        output.write(json.dumps({"test_id": row["test_id"], "state": row["state"], **safe_result}, ensure_ascii=False) + "\n")
                except (PolicyInputError, ValueError, OverflowError) as exc:
                    counts["invalid_inputs"] += 1
                    if len(diagnostics) < 20:
                        diagnostics.append({"row": position, "code": exc.code if isinstance(exc, PolicyInputError) else "invalid_case_input"})
    finally:
        oracle.close()
    if not counts["inputs"]:
        diagnostics.append({"code": "empty_cases"})
    return {"valid": bool(counts["inputs"]) and not counts["mismatched_inputs"] and not counts["invalid_inputs"], "version": engine.version,
            "snapshot_checksum": engine.checksum, "as_of": as_of.isoformat(), "counts": dict(counts),
            "mismatches": mismatches, "errors": diagnostics,
            "scope": "policy evaluation only; no model calls, ingestion, activation or case changes"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder V2/V3/V4 containing configuration and policy_cases.csv")
    parser.add_argument("--cases", type=Path, help="Optional separate input CSV")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 29))
    parser.add_argument("--output", type=Path, help="Optional JSONL policy results; never includes complaint/answer values")
    args = parser.parse_args(argv)
    try:
        if args.output and args.output.resolve() in {(args.folder / name).resolve() for name in ["department_directory.csv", "grievance_category_master.csv", "local_rules.csv", "fields.csv", "policy_cases.csv"]}:
            raise ValueError("output_conflicts_with_source")
        if args.output and args.cases and args.output.resolve() == args.cases.resolve():
            raise ValueError("output_conflicts_with_source")
        if args.output:
            # Exclusive creation prevents overwriting any supplied or existing artifact.
            with args.output.open("x", encoding="utf-8") as output:
                result = compare_cases(args.folder, cases=args.cases, as_of=args.as_of, output=output)
        else:
            result = compare_cases(args.folder, cases=args.cases, as_of=args.as_of)
    except (OSError, ValueError, csv.Error):
        result = {"valid": False, "errors": [{"code": "input_or_output", "message": "Check the input folder/date and choose a new output file."}]}
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
