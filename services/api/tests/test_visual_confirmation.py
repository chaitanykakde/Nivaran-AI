"""Visual model support remains advisory even when location is claimed supported."""

import importlib.util
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "visual_confirmation_worker", ROOT / "services/judge-worker/worker.py"
)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


def test_visual_pass_requires_human_confirmation(monkeypatch):
    from agents.judge import evidence

    monkeypatch.setenv("NIVARAN_WORKFLOW_REVIEW", "1")
    monkeypatch.setattr(evidence, "visual_findings", lambda *args: ())
    output = BytesIO()
    Image.new("RGB", (128, 128), (30, 90, 150)).save(output, "PNG")

    class Store:
        def read(self, key):
            return output.getvalue()

    monkeypatch.setattr(worker, "get_attachment_store", lambda: Store())
    now = datetime.now(UTC)
    photos = [
        {
            "storage_key": str(i),
            "image_sha256": str(i),
            "normalized_pixel_sha256": str(i),
            "uploaded_at": now,
            "intake_image_summary": None,
        }
        for i in range(2)
    ]
    brief = {
        "expected_solution": "Repair road",
        "requires_visual_proof": True,
        "department_checklists": {
            "D001": [
                {
                    "id": "repair",
                    "requirement": "Show the repaired road",
                    "evidence_kind": "VISUAL",
                }
            ]
        },
    }
    verdict, _ = worker._assess(
        {
            "verification_brief": brief,
            "department_id": "D001",
            "disputed_at": None,
            "policy_evidence_mode": "before_after",
            "completion_note": "Repaired road",
        },
        photos[:1],
        photos[1:],
        {
            "verdict": "PASS",
            "confidence": 0.99,
            "matched_items": ["repair"],
            "mismatch_reason": None,
            "location_match": "SUPPORTED",
        },
    )
    assert verdict.verdict == "PASS" and verdict.requires_human_review
    assert "VISUAL_CONFIRMATION_REQUIRED" in verdict.evidence_findings


def test_documented_pass_keeps_existing_policy_eligible_path(monkeypatch):
    monkeypatch.setenv("NIVARAN_WORKFLOW_REVIEW", "1")
    brief = {
        "expected_solution": "Restore water",
        "requires_visual_proof": False,
        "department_checklists": {
            "D002": [
                {
                    "id": "repair",
                    "requirement": "Document pressure test",
                    "evidence_kind": "DOCUMENTED",
                }
            ]
        },
    }
    verdict, _ = worker._assess(
        {
            "verification_brief": brief,
            "department_id": "D002",
            "disputed_at": None,
            "policy_evidence_mode": "officer_note",
            "completion_note": "Pressure tested for 15 minutes",
        },
        [],
        [],
        {
            "verdict": "PASS",
            "confidence": 0.99,
            "matched_items": ["repair"],
            "mismatch_reason": None,
        },
    )
    assert verdict.verdict == "PASS" and not verdict.requires_human_review
