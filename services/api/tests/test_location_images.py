"""GPS share, optional multi-photo attachments, out-of-jurisdiction, and tool guards."""

from __future__ import annotations

import uuid

import pytest

from domain.attachment_store import LocalAttachmentStore, sniff_image_mime
from domain.draft_service import DraftService, DraftServiceError
from domain.goal_agent import GoalIntakeAgent
from domain.goal_llm import ScriptedGoalLLM
from domain.intake_catalog import resolve_taluka_query
from domain.intake_tools import IntakeToolbox, has_concrete_spot, is_bare_taluka
from domain.location_geo import inside_nanded, nearest_taluka
from domain.publisher import InMemoryPublisher
from domain.repository import InMemoryRepository
from nivaran_contracts import Channel, StartSessionRequest

# 1x1 PNG
# A complete, valid 1x1 PNG: malformed images are now rejected at upload.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c49444154789c63f8ffff3f0005fe02fe0def46b80000000049454e44ae426082"
)


def _tools(*calls):
    return {"tool_calls": [{"name": name, "arguments": args} for name, args in calls]}


def _say(message: str, ready: bool = False, intent: str = "NEW_GRIEVANCE"):
    return {
        "tool_calls": [],
        "citizen_message": message,
        "intent": intent,
        "ready_for_confirm": ready,
        "detected_language": "en",
    }


def _svc(script):
    repo = InMemoryRepository()
    llm = ScriptedGoalLLM(script=script)
    agent = GoalIntakeAgent(repo, llm=llm, toolbox=IntakeToolbox(repo))
    return DraftService(repo, InMemoryPublisher(), intake_agent=agent), repo, llm


def test_nanded_gps_resolves_taluka():
    assert inside_nanded(19.15, 77.32) is True
    name, taluka_id = nearest_taluka(19.15, 77.32)
    assert name == "Nanded"
    assert taluka_id == "T015"
    assert nearest_taluka(18.52, 73.85) is None


def test_out_of_district_taluka_resolution():
    res = resolve_taluka_query("Pune")
    assert res["status"] == "OUT_OF_DISTRICT"
    assert "Aaple Sarkar" in res["suggested_portals"][0]


def test_bare_taluka_rejected_as_concrete_spot(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    assert is_bare_taluka("Nanded") is True
    assert is_bare_taluka("nanded district") is True
    assert is_bare_taluka("Nanded bus stand") is False

    script = [
        _tools(
            ("update_draft", {
                "primary_category_id": "C003",
                "taluka_id": "T015",
                "nearby_landmark": "Nanded",
            }),
            ("prepare_confirmation_card", {"draft_id": "x"}),
        ),
        _say("Where in Nanded is the pipe leak?"),
    ]
    svc, repo, _ = _svc(script)
    start = svc.start_session(
        StartSessionRequest(channel=Channel.WEB, message_id=str(uuid.uuid4()), text="water leak in nanded")
    )
    draft = repo.get_draft(start.draft_id)
    assert draft.nearby_landmark is None
    assert has_concrete_spot(draft) is False
    assert start.status.value == "NEEDS_INFO"
    assert any(a.get("type") == "REQUEST_LOCATION" for a in start.ui_actions)
    assert not any(a.get("type") == "REQUEST_IMAGES" for a in start.ui_actions)


def test_png_sniff_local_store_save_and_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    assert sniff_image_mime(_PNG, "image/png") == "image/png"
    store = LocalAttachmentStore(tmp_path)
    key = store.save("draft-1", _PNG, "image/png")
    assert store.read(key) == _PNG
    store.delete(key)
    assert not store.path_for(key).exists()


def test_gps_share_inside_nanded_is_deterministic_and_offers_photos(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    script = [
        _tools(
            ("update_draft", {"primary_category_id": "C003", "taluka_id": "T015"}),
            ("request_current_location", {"reason": "need spot"}),
        ),
        _say("Are you at the spot right now?"),
    ]
    svc, repo, _ = _svc(script)
    start = svc.start_session(
        StartSessionRequest(channel=Channel.WEB, message_id=str(uuid.uuid4()), text="pipe leak in nanded")
    )
    assert any(a.get("type") == "REQUEST_LOCATION" for a in start.ui_actions)

    located = svc.apply_location(repo.get_draft(start.draft_id), latitude=19.15, longitude=77.32)
    draft = repo.get_draft(start.draft_id)
    assert draft.latitude == 19.15
    assert draft.longitude == 77.32
    assert draft.location_source == "GPS"
    assert draft.taluka_id == "T015"
    assert located.draft_card.latitude == 19.15
    assert located.status.value == "NEEDS_INFO"
    assert [a.get("type") for a in located.ui_actions] == ["REQUEST_IMAGES"]

    skipped = svc.skip_supporting_images(draft)
    assert skipped.status.value == "AWAITING_CONFIRM"
    assert skipped.ui_actions == []

    confirmed = svc.confirm(repo.get_draft(start.draft_id))
    grievance = repo.get_grievance(confirmed.grievance_id)
    assert grievance.location_source == "GPS"
    assert grievance.latitude == 19.15


def test_gps_share_outside_nanded_explains_and_does_not_fabricate_taluka(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    script = [
        _tools(
            ("update_draft", {"primary_category_id": "C003"}),
            ("request_current_location", {"reason": "need spot"}),
        ),
        _say("Please share your location."),
    ]
    svc, repo, _ = _svc(script)
    start = svc.start_session(
        StartSessionRequest(channel=Channel.WEB, message_id=str(uuid.uuid4()), text="broken pipe")
    )
    # Pune coordinates (outside Nanded district)
    located = svc.apply_location(repo.get_draft(start.draft_id), latitude=18.5204, longitude=73.8567)
    draft = repo.get_draft(start.draft_id)
    assert draft.taluka_id is None
    assert draft.broad_location_taluka is None
    assert located.status.value == "NEEDS_INFO"
    assert located.ui_actions == []
    assert "outside Nanded" in (located.citizen_message or "")
    assert "Aaple Sarkar" in (located.citizen_message or "")


def test_multi_photo_upload_delete_limit_and_done_links_on_confirm(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    script = [
        _tools(
            ("update_draft", {
                "primary_category_id": "C003",
                "taluka_id": "T015",
                "nearby_landmark": "Nanded bus stand",
            }),
            ("prepare_confirmation_card", {"draft_id": "x"}),
        ),
        # Deliberately contradicting message: _finalize must replace it with photo prompt
        _say("Please tap Confirm to submit.", ready=True),
    ]
    svc, repo, _ = _svc(script)
    start = svc.start_session(
        StartSessionRequest(
            channel=Channel.WEB,
            message_id=str(uuid.uuid4()),
            text="pipe leakage at nanded bus stand",
        )
    )
    assert start.status.value == "NEEDS_INFO"
    assert [a.get("type") for a in start.ui_actions] == ["REQUEST_IMAGES"]
    assert "photo" in (start.citizen_message or "").lower()
    assert "tap confirm" not in (start.citizen_message or "").lower()

    # Upload 1st and 2nd photo: stays in NEEDS_INFO with REQUEST_IMAGES so user can attach up to 3
    up1 = svc.add_attachment(repo.get_draft(start.draft_id), data=_PNG, declared_mime="image/png")
    assert len(up1.attachments) == 1
    assert up1.status.value == "NEEDS_INFO"
    assert [a.get("type") for a in up1.ui_actions] == ["REQUEST_IMAGES"]

    up2 = svc.add_attachment(repo.get_draft(start.draft_id), data=_PNG, declared_mime="image/png")
    assert len(up2.attachments) == 2

    # Remove 1st photo
    first_id = up2.attachments[0]["id"]
    after_del = svc.remove_attachment(repo.get_draft(start.draft_id), first_id)
    assert len(after_del.attachments) == 1

    # Upload 2 more -> total 3
    svc.add_attachment(repo.get_draft(start.draft_id), data=_PNG, declared_mime="image/png")
    up3 = svc.add_attachment(repo.get_draft(start.draft_id), data=_PNG, declared_mime="image/png")
    assert len(up3.attachments) == 3

    # 4th photo blocked with 409
    with pytest.raises(DraftServiceError) as exc:
        svc.add_attachment(repo.get_draft(start.draft_id), data=_PNG, declared_mime="image/png")
    assert exc.value.status_code == 409

    # Tap "Continue to Review" -> instant AWAITING_CONFIRM
    done = svc.finish_attachments(repo.get_draft(start.draft_id))
    assert done.status.value == "AWAITING_CONFIRM"
    assert done.ui_actions == []
    assert len(done.attachments) == 3

    confirmed = svc.confirm(repo.get_draft(start.draft_id))
    linked = repo.list_attachments_for_grievance(confirmed.grievance_id)
    assert len(linked) == 3
    grievance = repo.get_grievance(confirmed.grievance_id)
    assert "Nanded bus stand" in (grievance.broad_location_locality or "")
    assert grievance.nearby_landmark == "Nanded bus stand"


def test_photo_skip_does_not_nag(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    script = [
        _tools(
            ("update_draft", {
                "primary_category_id": "C003",
                "taluka_id": "T015",
                "nearby_landmark": "Nanded bus stand",
            }),
            ("prepare_confirmation_card", {"draft_id": "x"}),
        ),
        _say("Would you like to attach a photo?", ready=True),
    ]
    svc, repo, _ = _svc(script)
    start = svc.start_session(
        StartSessionRequest(channel=Channel.WEB, message_id=str(uuid.uuid4()), text="leak at bus stand nanded")
    )
    skipped = svc.skip_supporting_images(repo.get_draft(start.draft_id))
    assert skipped.status.value == "AWAITING_CONFIRM"
    assert skipped.ui_actions == []
    confirmed = svc.confirm(repo.get_draft(start.draft_id))
    assert repo.list_attachments_for_grievance(confirmed.grievance_id) == []


def test_greeting_and_out_of_jurisdiction_never_prompt_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    # 1. Greeting -> no category, no location button, no photo button
    svc1, _, _ = _svc([_say("Hello! How can I help with a civic issue in Nanded?", intent="UNCLEAR_OR_NON_CIVIC")])
    r1 = svc1.start_session(
        StartSessionRequest(channel=Channel.WEB, message_id=str(uuid.uuid4()), text="hello")
    )
    assert r1.status.value == "NEEDS_INFO"
    assert r1.ui_actions == []
    assert r1.draft_card.category_id is None

    # 2. Out of district (Pune) -> resolve_taluka detects OUT_OF_DISTRICT -> no tools, no category
    svc2, _, _ = _svc([
        _tools(("resolve_taluka", {"query": "Pune"})),
        _say(
            "Nivaran-AI only serves Nanded district. Please use Aaple Sarkar or PMC Care for Pune.",
            intent="OUT_OF_JURISDICTION",
        ),
    ])
    r2 = svc2.start_session(
        StartSessionRequest(channel=Channel.WEB, message_id=str(uuid.uuid4()), text="pothole in Pune")
    )
    assert r2.intent == "OUT_OF_JURISDICTION"
    assert r2.status.value == "NEEDS_INFO"
    assert r2.ui_actions == []
    assert r2.draft_card.category_id is None

    # 3. Out of scope (private Wi-Fi / ISP) -> no tools, no forced C015
    svc3, _, _ = _svc([
        _say(
            "Private internet outages are handled by your ISP or TRAI rather than Nanded municipal services.",
            intent="OUT_OF_SCOPE",
        ),
    ])
    r3 = svc3.start_session(
        StartSessionRequest(channel=Channel.WEB, message_id=str(uuid.uuid4()), text="my jio fiber wifi is down")
    )
    assert r3.intent == "OUT_OF_SCOPE"
    assert r3.ui_actions == []
    assert r3.draft_card.category_id is None


def test_sensitive_attachment_requires_scoped_officer_token(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from deps import get_repo
    from domain.records import AttachmentRecord, GrievanceRecord
    from guards.officer_auth import OfficerPrincipal, issue_token
    from main import app
    from nivaran_contracts import GrievanceStatus, PrivacyMode, Urgency

    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("OFFICER_JWT_SECRET", "test-secret-for-attachments")

    from domain.attachment_store import LocalAttachmentStore

    store = LocalAttachmentStore(tmp_path)
    key = store.save("draft-sens-1", _PNG, "image/png")
    repo = get_repo()
    gid = "GRV-2026-999001"
    repo.create_grievance(
        GrievanceRecord(
            grievance_id=gid,
            draft_id="draft-sens-1",
            category_id="C017",
            responsible_department_id="D017",
            priority=Urgency.CRITICAL,
            privacy_mode=PrivacyMode.MASKED_RELAY,
            sensitive=True,
            identity_hiding=True,
            scrubbed_summary="Confidential women safety report",
            status=GrievanceStatus.IN_REVIEW,
        )
    )
    att_id = str(uuid.uuid4())
    repo.add_attachment(
        AttachmentRecord(
            id=att_id,
            draft_id="draft-sens-1",
            grievance_id=gid,
            storage_key=key,
            mime_type="image/png",
            size_bytes=len(_PNG),
        )
    )

    client = TestClient(app)
    assert client.get(f"/api/attachments/{att_id}").status_code == 401

    wrong_dept = issue_token(OfficerPrincipal("u2", "officer.d002", "OFFICER", "D002", None, True))
    assert client.get(
        f"/api/attachments/{att_id}", headers={"Authorization": f"Bearer {wrong_dept}"}
    ).status_code == 403

    right_dept = issue_token(OfficerPrincipal("u17", "officer.d017", "OFFICER", "D017", None, True))
    ok = client.get(
        f"/api/attachments/{att_id}", headers={"Authorization": f"Bearer {right_dept}"}
    )
    assert ok.status_code == 200
    assert ok.content == _PNG


def test_two_disputes_unlock_proof_photo_and_citizen_sees_resolution_photo(tmp_path, monkeypatch):
    import uuid
    from datetime import datetime, timedelta, timezone
    from fastapi.testclient import TestClient
    import deps
    from main import app
    from domain.attachment_store import LocalAttachmentStore
    from domain.records import AttachmentRecord, GrievanceRecord
    from nivaran_contracts import GrievanceStatus, PrivacyMode, Urgency

    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    repo = deps.get_repo()
    gid = "GRV-2026-999998"
    repo.create_grievance(
        GrievanceRecord(
            grievance_id=gid,
            draft_id="draft-disp-1",
            category_id="C003",
            responsible_department_id="D002",
            priority=Urgency.HIGH,
            privacy_mode=PrivacyMode.ANONYMOUS,
            scrubbed_summary="Water pipe burst near station",
            status=GrievanceStatus.RESOLVED_PENDING_ACK,
            resolution_text="Replaced broken valve",
        )
    )
    receipt = "rcpt-test-two-disputes"
    repo.add_receipt(gid, receipt, datetime.now(timezone.utc) + timedelta(days=7))
    client = TestClient(app)

    # 1st dispute -> dispute_count == 1 -> proof_photo_required stays False
    d1 = client.post(f"/api/grievances/{gid}/feedback", json={"decision": "DISPUTE", "receipt_token": receipt})
    assert d1.status_code == 200 and d1.json()["status"] == "DISPUTED"
    st1 = client.get(f"/api/grievances/{gid}").json()
    assert st1["dispute_count"] == 1
    assert st1["proof_photo_required"] is False

    # Officer reopens (must NOT double-increment dispute_count!) and resolves again
    svc = deps.get_service()
    svc.officer_reopen(gid)
    g = repo.get_grievance(gid)
    assert g.dispute_count == 1
    g.status = GrievanceStatus.RESOLVED
    repo.save_grievance(g)

    # 2nd dispute -> dispute_count == 2 -> proof_photo_required becomes True!
    d2 = client.post(f"/api/grievances/{gid}/feedback", json={"decision": "DISPUTE", "receipt_token": receipt})
    assert d2.status_code == 200 and d2.json()["status"] == "DISPUTED"
    st2 = client.get(f"/api/grievances/{gid}").json()
    assert st2["dispute_count"] == 2
    assert st2["proof_photo_required"] is True

    # Attach department completion proof photo and confirm citizen status exposes it
    store = LocalAttachmentStore(tmp_path)
    key = store.save(f"resolution-proof/{gid}", _PNG, "image/png")
    proof_id = str(uuid.uuid4())
    repo.add_attachment(
        AttachmentRecord(
            id=proof_id,
            draft_id=None,
            grievance_id=gid,
            storage_key=key,
            mime_type="image/png",
            size_bytes=len(_PNG),
            kind="resolution_proof",
            uploaded_by="officer.d002",
            caption="New pipe fitted and tested",
        )
    )
    g = repo.get_grievance(gid)
    g.status = GrievanceStatus.RESOLVED_PENDING_ACK
    repo.save_grievance(g)

    st3 = client.get(f"/api/grievances/{gid}").json()
    assert len(st3["resolution_photos"]) == 1
    assert st3["resolution_photos"][0]["caption"] == "New pipe fitted and tested"
    img = client.get(st3["resolution_photos"][0]["preview_url"])
    assert img.status_code == 200 and img.content == _PNG

    # Citizen confirms RESOLVED_PENDING_ACK -> transitions cleanly to CLOSED!
    ok = client.post(f"/api/grievances/{gid}/feedback", json={"decision": "CONFIRM", "receipt_token": receipt})
    assert ok.status_code == 200 and ok.json()["status"] == "CLOSED"
