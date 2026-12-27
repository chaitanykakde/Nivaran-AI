"""Photo relevance messages and upload rejection stay offline in tests."""

from __future__ import annotations

import uuid

import pytest

from domain.draft_service import DraftServiceError
from domain.photo_relevance import mismatch_message, photo_check_enabled, rejection_for_photo
from nivaran_contracts import Channel, StartSessionRequest

from test_location_images import _PNG, _say, _svc, _tools


def test_photo_check_stays_off_during_pytest():
    assert photo_check_enabled() is False
    assert (
        rejection_for_photo(
            image=_PNG,
            mime="image/png",
            category_label="Water leakage",
            scrubbed_summary="pipe leakage",
            language="en",
        )
        is None
    )


def test_mismatch_message_names_the_seen_photo_and_the_issue():
    message = mismatch_message("en", "water leakage", "a cloud")
    assert "cloud" in message
    assert "water leakage" in message
    assert "upload" in message.lower()


def test_clear_mismatch_is_rejected_before_the_photo_is_stored(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    script = [
        _tools(
            (
                "update_draft",
                {
                    "primary_category_id": "C003",
                    "taluka_id": "T015",
                    "nearby_landmark": "Nanded bus stand",
                },
            ),
            ("prepare_confirmation_card", {"draft_id": "x"}),
        ),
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

    def reject(**_kwargs):
        return "This photo looks like a cloud, not water leakage. Please upload a clear photo of the water leakage."

    monkeypatch.setattr("domain.photo_relevance.rejection_for_photo", reject)
    with pytest.raises(DraftServiceError) as exc:
        svc.add_attachment(repo.get_draft(start.draft_id), data=_PNG, declared_mime="image/png")
    assert exc.value.status_code == 422
    assert "cloud" in str(exc.value)
    assert repo.list_attachments_for_draft(start.draft_id) == []
