"""Known transport tags persist independently of reply preference and location."""

from uuid import uuid4


def source_workflows(lab, *, live=False):
    channels = (
        ["WEB", "EMAIL", "TELEGRAM", "MCP", "VOICE"]
        if live
        else ["WEB", "APP", "WHATSAPP", "EMAIL", "TELEGRAM", "MCP", "VOICE"]
    )
    for channel in channels:
        draft = lab.call(
            "POST",
            "/api/intake/session/start",
            json={
                "channel": channel,
                "message_id": str(uuid4()),
                "text": "I want to report a broken water pipeline leaking continuously at Municipal School main entrance in Nanded taluka. Please register my complaint.",
            },
        )
        assert draft["draft_card"]["category_id"] == "C003", (
            channel,
            draft["draft_card"]["category_id"],
        )
        assert draft["policy_answers"]["channel"] == (
            "email" if channel == "EMAIL" else "portal"
        )
        assert "channel" not in {item["field_id"] for item in draft["field_errors"]}
        with lab.connect() as db:
            row = db.execute(
                "SELECT channel FROM intake_drafts WHERE draft_id=%s",
                (draft["draft_id"],),
            ).fetchone()
            assert row["channel"] == channel
    lab.check(
        ("Real-model" if live else "Deterministic")
        + " cloud intake recognizes source automatically and defaults reply preference without a source question",
        channels=channels,
    )
