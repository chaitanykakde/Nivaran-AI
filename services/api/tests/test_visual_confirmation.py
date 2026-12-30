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


def _documented(monkeypatch, **fixture):
    monkeypatch.setenv("NIVARAN_WORKFLOW_REVIEW", "1")
    items = [{"id": name, "requirement": name, "evidence_kind": "DOCUMENTED"} for name in ("work", "check")]
    return worker._assess(
        {
            "verification_brief": {
                "expected_solution": "Restore water",
                "requires_visual_proof": False,
                "department_checklists": {"D002": items},
            },
            "department_id": "D002",
            "disputed_at": None,
            "policy_evidence_mode": "officer_note",
            "completion_note": "valve was closed by mistake, opened it, taps are running",
        },
        [],
        [],
        {"verdict": "PASS", "confidence": 0.7, "matched_items": ["work", "check"], "mismatch_reason": None, **fixture},
    )[0]


def test_moderate_confidence_documented_pass_is_accepted(monkeypatch):
    assert _documented(monkeypatch).verdict == "PASS"


def test_low_confidence_or_unanswered_item_still_needs_revision(monkeypatch):
    assert _documented(monkeypatch, confidence=0.59).verdict == "REVISION_REQUESTED"
    assert _documented(monkeypatch, matched_items=["work"]).verdict == "REVISION_REQUESTED"


def test_rejection_without_a_reason_uses_the_explanation(monkeypatch):
    from agents.judge import service
    from agents.provider import Usage

    def generated(stage, prompt, context, schema, **kwargs):
        return schema(verdict="REVISION_REQUESTED", confidence=0.9, matched_items=[],
                      public_explanation=["The work is still pending."]), Usage("test", None, None)

    monkeypatch.setattr(service, "generate", generated)
    verdict, _ = service.judge({"checklist": [{"id": "work"}], "evidence_mode": "DOCUMENTED"})
    assert verdict.verdict == "REVISION_REQUESTED"
    assert verdict.mismatch_reason == "The work is still pending."


def test_missing_baseline_does_not_require_a_photo_for_visual_checklists(monkeypatch):
    from agents.provider import Usage
    from nivaran_contracts.verification import JudgeVerdict

    def judge(context, *, images, fixture):
        assert context["evidence_mode"] == "DOCUMENTED"
        assert context["checklist"][0]["evidence_kind"] == "DOCUMENTED"
        assert not images
        return JudgeVerdict(verdict="PASS", confidence=.9, matched_items=["work"], mismatch_reason=None), Usage("fixture", None, None)

    monkeypatch.setattr(worker, "judge", judge)
    monkeypatch.setenv("NIVARAN_WORKFLOW_REVIEW", "1")
    verdict, _ = worker._assess({
        "verification_brief": {
            "expected_solution": "Restore water",
            "requires_visual_proof": True,
            "department_checklists": {"D002": [
                {"id": "work", "requirement": "Verify service", "evidence_kind": "VISUAL"},
            ]},
        },
        "department_id": "D002", "disputed_at": None, "policy_evidence_mode": "before_after",
        "completion_note": "The valve was opened and we verified service at the standpipe.",
    }, [], [], None)
    assert verdict.verdict == "PASS" and not verdict.requires_human_review


def test_disputed_order_with_no_baseline_accepts_fresh_after_for_human_review(monkeypatch):
    from datetime import timedelta

    monkeypatch.setenv("NIVARAN_WORKFLOW_REVIEW", "1")
    output = BytesIO()
    Image.new("RGB", (128, 128), (30, 90, 150)).save(output, "PNG")

    class Store:
        def read(self, key):
            return output.getvalue()

    monkeypatch.setattr(worker, "get_attachment_store", lambda: Store())
    now = datetime.now(UTC)
    row = {
        "verification_brief": {
            "expected_solution": "Restore water", "requires_visual_proof": True,
            "department_checklists": {"D002": [
                {"id": "work", "requirement": "Verify service", "evidence_kind": "VISUAL"},
            ]},
        },
        "department_id": "D002", "disputed_at": now, "completion_note": "Repaired the main.",
    }
    fixture = {"verdict": "PASS", "confidence": .95, "matched_items": ["work"],
               "location_match": "UNCERTAIN", "mismatch_reason": None}
    photo = {"storage_key": "fixture", "image_sha256": "after", "normalized_pixel_sha256": "after",
             "uploaded_at": now + timedelta(seconds=1)}
    verdict, _ = worker._assess(row, [], [photo], fixture)
    assert verdict.verdict == "PASS" and verdict.requires_human_review
    stale, _ = worker._assess(row, [], [{**photo, "uploaded_at": now - timedelta(seconds=1)}], fixture)
    assert stale.verdict == "REVISION_REQUESTED"


def test_wrong_location_requests_revision_without_marking_completed(monkeypatch):
    from unittest.mock import Mock
    from types import SimpleNamespace
    from agents.provider import Usage
    from nivaran_contracts.verification import JudgeVerdict

    db = Mock()
    monkeypatch.setattr(worker, "audit", Mock())
    advance = Mock()
    monkeypatch.setattr(worker, "mark_ready_for_approval", advance)
    verdict = JudgeVerdict(verdict="REVISION_REQUESTED", confidence=.9, matched_items=[],
                           mismatch_reason="Can you show the repair at the reported location?",
                           requires_human_review=True, location_match="MISMATCH")
    worker._apply(db, {}, {"id": "task", "verification_attempts": 0},
                  SimpleNamespace(incident_id="incident", submission_version=1),
                  verdict, Usage("fixture", None, None), "Road patched", False)
    assert db.execute.call_args_list[0].args[1][0] == "REVISION_REQUESTED"
    advance.assert_not_called()
