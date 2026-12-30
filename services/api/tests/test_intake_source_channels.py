"""Sources are supplied by transports; reply preferences follow policy/privacy."""

# ruff: noqa: F811
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from domain.policy_intake import apply
from domain.records import DraftRecord
from nivaran_catalog.live_policy import current
from nivaran_contracts import PrivacyMode
from test_policy_runtime import (
    activate,
    runtime,  # noqa: F401
)


@pytest.mark.parametrize(
    "channel,expected",
    [
        ("WEB", "portal"),
        ("APP", "portal"),
        ("WHATSAPP", "portal"),
        ("EMAIL", "email"),
        ("TELEGRAM", "portal"),
        ("MCP", "portal"),
        ("VOICE", "portal"),
    ],
)
def test_source_and_reply_default_persist_without_a_source_question(
    runtime, channel, expected
):
    with runtime() as db:
        activate(db, "V2", None)
        activate(db, "V3", "V2")
        activate(db, "V4", "V3")
        draft = DraftRecord(
            draft_id=str(uuid4()),
            channel=channel,
            idempotency_key=channel + ":fixture",
            category_id="C003",
            broad_location_taluka="Nanded",
            created_at=datetime.now(UTC),
        )
        result = apply(draft, current(db))
        assert draft.ext_metadata["policy_answers"]["channel"] == expected
        assert "channel" not in {e.field_id for e in result.field_errors}
        db.execute(
            "INSERT INTO intake_drafts(draft_id,channel,idempotency_key,status,expires_at) VALUES (%s,%s,%s,'DRAFT',now()+interval '1 day')",
            (draft.draft_id, channel, draft.idempotency_key),
        )
        assert (
            db.execute(
                "SELECT channel FROM intake_drafts WHERE draft_id=%s", (draft.draft_id,)
            ).fetchone()["channel"]
            == channel
        )


def test_explicit_preference_and_protected_email_are_preserved_safely(runtime):
    with runtime() as db:
        activate(db, "V2", None)
        activate(db, "V3", "V2")
        activate(db, "V4", "V3")
        draft = DraftRecord(
            draft_id=str(uuid4()),
            channel="EMAIL",
            idempotency_key="EMAIL:explicit",
            category_id="C003",
            broad_location_taluka="Nanded",
            created_at=datetime.now(UTC),
        )
        draft.ext_metadata["policy_answers"] = {"channel": "sms"}
        apply(draft, current(db))
        assert draft.ext_metadata["policy_answers"]["channel"] == "sms"
        # Current category rules can protect a case even before draft flags update.
        draft.category_id = "C019"
        draft.ext_metadata["policy_answers"] = {}
        result = apply(draft, current(db))
        assert result.mask_identity and draft.privacy_mode == PrivacyMode.MASKED_RELAY
        assert draft.ext_metadata["policy_answers"]["channel"] == "portal"
