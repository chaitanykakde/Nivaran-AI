from datetime import datetime, timedelta, timezone

import pytest

from agents.judge.prechecks import reject_evidence
from agents.judge.service import judge
from agents.planner.service import plan
from nivaran_contracts.agent_tools import DepartmentTask
from services.tools.sla import tier
from services.tools.work_orders import dependencies


@pytest.mark.parametrize(("elapsed","remaining","expected"), [
    (.49, 25000, None), (.5, 25000, "WATCH"), (.75, 25000, "HIGH_RISK"),
    (.01, 21599, "HIGH_RISK"), (.01, 3600, "CRITICAL"), (.01, 0, "BREACHED"),
])
def test_sla_thresholds(elapsed, remaining, expected):
    alert = tier(elapsed, remaining)
    assert (alert[0] if alert else None) == expected


@pytest.mark.parametrize("field", ["image_sha256", "normalized_pixel_sha256"])
def test_duplicate_proof(field):
    now = datetime.now(timezone.utc)
    before = {"image_sha256":"a","normalized_pixel_sha256":"b","uploaded_at":now}
    after = {"image_sha256":"c","normalized_pixel_sha256":"d","uploaded_at":now}
    after[field] = before[field]
    assert "matches" in reject_evidence([before], [after], requires_visual=True, disputed_at=None)


def test_dispute_requires_strictly_newer_proof():
    now = datetime.now(timezone.utc)
    after = {"image_sha256":"a","normalized_pixel_sha256":"b","uploaded_at":now}
    assert reject_evidence([], [after], requires_visual=False, disputed_at=now)
    assert reject_evidence([], [after], requires_visual=True, disputed_at=now-timedelta(seconds=1)) is None


def test_reject_dependency_cycle():
    tasks = [
        DepartmentTask(department_id="D001", instructions="Inspect", depends_on_department_ids=["D002"]),
        DepartmentTask(department_id="D002", instructions="Repair", depends_on_department_ids=["D001"]),
    ]
    with pytest.raises(ValueError, match="cycle"):
        dependencies(tasks, {"D001","D002"})


def test_fixture_usage_is_unknown_and_requires_no_provider():
    disposition, planner_usage = plan({}, fixture={
        "plan_summary":"Send uncertain scope for officer review","confidence":.5,"reason_code":"AMBIGUOUS",
        "tool_calls":[{"tool":"handoff_to_human","reason_code":"AMBIGUOUS","draft_brief":"Confirm exact location"}],
        "verification_brief":None,
    })
    verdict, judge_usage = judge({}, fixture={
        "verdict":"REVISION_REQUESTED","confidence":.98,"matched_items":[],"mismatch_reason":"Repair not visible",
    })
    assert disposition.tool_calls[0].tool == "handoff_to_human"
    assert verdict.verdict == "REVISION_REQUESTED"
    assert planner_usage.input_tokens is None and judge_usage.output_tokens is None


@pytest.mark.parametrize("mode", ["DOCUMENTED", "VISUAL"])
def test_judge_evidence_policy_takes_priority_over_legacy_checklist(monkeypatch, mode):
    from agents.judge import service

    def inspect_request(_role, prompt, context, schema, **_options):
        assert ("can document those facts by itself" in prompt) == (mode == "DOCUMENTED")
        assert context["evidence_mode"] == mode
        return schema(verdict="PASS", confidence=.96, matched_items=["repair"]), None

    monkeypatch.setattr(service, "generate", inspect_request)
    verdict, _ = judge({
        "evidence_mode": mode,
        "checklist": [{"id": "repair", "requirement": "Supply dated visual evidence of the repair."}],
        "completion_note": "Replaced the seal and verified zero leaks during a pressure test.",
    })
    assert verdict.matched_items == ["repair"]


def test_vision_falls_back_only_to_configured_model(monkeypatch):
    from agents import vision

    class Response:
        def json(self):
            return {"usageMetadata":{"promptTokenCount":10,"candidatesTokenCount":2}}

    def unavailable(*args, **kwargs):
        raise RuntimeError("Image input unavailable")

    monkeypatch.setenv("DEEPSEEK_VISION_MODEL", "fixture-primary")
    monkeypatch.setenv("GEMINI_VISION_MODEL", "fixture-fallback")
    monkeypatch.setattr(vision, "deepseek_api_keys", lambda: ["fixture"])
    monkeypatch.setattr(vision, "gemini_api_keys", lambda: ["fixture"])
    monkeypatch.setattr(vision, "post_deepseek_chat", unavailable)
    monkeypatch.setattr(vision, "post_gemini", lambda *args, **kwargs: Response())
    monkeypatch.setattr(vision, "gemini_interactions_text", lambda payload: "{}")

    assert vision.complete_vision("fixture", (("image/jpeg", b"fixture"),), timeout=1) == (
        "{}", "fixture-fallback", 10, 2,
    )
    monkeypatch.delenv("GEMINI_VISION_MODEL")
    with pytest.raises(RuntimeError, match="Image input unavailable"):
        vision.complete_vision("fixture", (("image/jpeg", b"fixture"),), timeout=1)


def test_completion_answers_follow_the_work_order_checklist():
    from fastapi import HTTPException
    from services.tools.submissions import completion_text

    checklist = [
        {"id": "cause", "requirement": "Document the cause.", "evidence_kind": "DOCUMENTED"},
        {"id": "repair", "requirement": "Show the installed cover.", "evidence_kind": "VISUAL"},
    ]
    text = completion_text(None, {"cause": "The hinge broke.", "repair": "Installed a new cover."}, checklist)
    assert "cause" in text and "The hinge broke." in text and "Installed a new cover." in text
    assert "Show the installed cover." not in text
    for answers in ({"cause": "Found a broken hinge."}, {"cause": " ", "repair": "Installed a new cover."},
                    {"cause": "Broken hinge.", "repair": "New cover.", "unrelated": "extra"}):
        with pytest.raises(HTTPException) as error:
            completion_text(None, answers, checklist)
        assert error.value.status_code == 422


def test_planner_photo_requirement_is_department_specific():
    from services.tools.proof_policy import requires_visual_checklist

    brief = {"requires_visual_proof": True, "department_checklists": {
        "D002": [{"id": "water-test", "evidence_kind": "DOCUMENTED"}],
        "D003": [{"id": "clear-road", "evidence_kind": "VISUAL"}],
    }}
    assert not requires_visual_checklist(brief, "D002")
    assert requires_visual_checklist(brief, "D003")
    assert not requires_visual_checklist(None, "D003")
