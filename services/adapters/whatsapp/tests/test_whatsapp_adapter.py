"""Offline, deterministic unit tests for the PARKED WhatsApp inbound adapter.

Covers: text mapping + idempotency key, image (caption) mapping with a MediaRef,
audio/voice parked server-STT behavior, status-only webhook ignored, and
malformed-payload validation. No network, no install beyond nivaran_contracts.
"""

from __future__ import annotations

import pytest

from nivaran_contracts import Channel, TranscriptSource

from whatsapp import (
    assert_no_raw_audio,
    is_whatsapp_webhook,
    map_whatsapp_webhook,
    transcribe_voice_note,
    validate_inbound,
)


# --- sample payload builders ---------------------------------------------


def _envelope(message: dict) -> dict:
    """Wrap a single WhatsApp message in a realistic Cloud API webhook."""
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "123456789",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "919900000000",
                                "phone_number_id": "111222333",
                            },
                            "contacts": [
                                {"wa_id": "919812345678", "profile": {"name": "Asha"}}
                            ],
                            "messages": [message],
                        },
                    }
                ],
            }
        ],
    }


def _text_message() -> dict:
    return {
        "from": "919812345678",
        "id": "wamid.TEXT001",
        "timestamp": "1700000000",
        "type": "text",
        "text": {"body": "Street light not working near ward 5"},
    }


def _image_message() -> dict:
    return {
        "from": "919812345678",
        "id": "wamid.IMG001",
        "timestamp": "1700000100",
        "type": "image",
        "image": {
            "id": "media-abc-123",
            "mime_type": "image/jpeg",
            "sha256": "deadbeef",
            "caption": "Overflowing garbage bin",
        },
    }


def _audio_message() -> dict:
    return {
        "from": "919812345678",
        "id": "wamid.AUD001",
        "timestamp": "1700000200",
        "type": "audio",
        "audio": {
            "id": "media-voice-999",
            "mime_type": "audio/ogg; codecs=opus",
            "voice": True,
        },
    }


def _status_only_webhook() -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "123456789",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "111222333"},
                            "statuses": [
                                {
                                    "id": "wamid.TEXT001",
                                    "status": "delivered",
                                    "timestamp": "1700000300",
                                    "recipient_id": "919812345678",
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


# --- tests ----------------------------------------------------------------


def test_text_message_maps_to_single_event():
    payload = _envelope(_text_message())
    assert is_whatsapp_webhook(payload) is True
    validate_inbound(payload)  # should not raise

    events = map_whatsapp_webhook(payload)
    assert len(events) == 1

    event = events[0]
    assert event.channel == Channel.WHATSAPP
    assert event.message_id == "wamid.TEXT001"
    assert event.text == "Street light not working near ward 5"
    assert event.transcript_source == TranscriptSource.CLIENT_STT
    assert event.media_refs == []
    assert event.auth_context.is_authenticated is False
    assert event.idempotency_key == "WHATSAPP:wamid.TEXT001"


def test_image_message_maps_with_media_ref_and_caption():
    events = map_whatsapp_webhook(_envelope(_image_message()))
    assert len(events) == 1

    event = events[0]
    assert event.message_id == "wamid.IMG001"
    # Caption becomes the text; image references the media id only (no bytes).
    assert event.text == "Overflowing garbage bin"
    assert len(event.media_refs) == 1
    ref = event.media_refs[0]
    assert ref.s3_key == "whatsapp/media-abc-123"
    assert ref.media_type == "image/jpeg"
    assert ref.has_exif_gps is False


def test_image_message_without_caption_has_text_none():
    msg = _image_message()
    del msg["image"]["caption"]
    events = map_whatsapp_webhook(_envelope(msg))
    assert len(events) == 1
    assert events[0].text is None
    assert len(events[0].media_refs) == 1


def test_audio_message_is_parked_server_stt_no_transcript():
    events = map_whatsapp_webhook(_envelope(_audio_message()))
    assert len(events) == 1

    event = events[0]
    assert event.message_id == "wamid.AUD001"
    # PARKED: never transcribed in Part 1 -> no text, flagged as server STT.
    assert event.text is None
    assert event.transcript_source == TranscriptSource.SERVER_STT
    assert len(event.media_refs) == 1
    assert event.media_refs[0].s3_key == "whatsapp/media-voice-999"


def test_transcribe_voice_note_is_parked_stub():
    with pytest.raises(NotImplementedError):
        transcribe_voice_note("media-voice-999")


def test_status_only_webhook_returns_empty():
    payload = _status_only_webhook()
    # Structurally valid, simply carries no inbound messages.
    validate_inbound(payload)
    assert map_whatsapp_webhook(payload) == []


def test_multiple_messages_in_one_webhook():
    payload = _envelope(_text_message())
    payload["entry"][0]["changes"][0]["value"]["messages"].append(_image_message())
    events = map_whatsapp_webhook(payload)
    assert [e.message_id for e in events] == ["wamid.TEXT001", "wamid.IMG001"]


@pytest.mark.parametrize(
    "bad_payload",
    [
        {},  # missing object
        {"object": "page", "entry": []},  # wrong object
        {"object": "whatsapp_business_account"},  # missing entry
        {"object": "whatsapp_business_account", "entry": {}},  # entry not a list
        {"object": "whatsapp_business_account", "entry": [{"id": "x"}]},  # no changes
        "not-a-dict",  # not an object at all
    ],
)
def test_validate_inbound_rejects_malformed(bad_payload):
    with pytest.raises(ValueError):
        validate_inbound(bad_payload)


def test_assert_no_raw_audio_blocks_inline_bytes():
    hostile = _envelope(_audio_message())
    # Simulate a payload that illegally inlines audio bytes.
    hostile["entry"][0]["changes"][0]["value"]["messages"][0]["audio"]["data"] = (
        "BASE64AUDIOBYTES=="
    )
    with pytest.raises(ValueError):
        assert_no_raw_audio(hostile)


def test_assert_no_raw_audio_passes_mapped_events():
    events = map_whatsapp_webhook(_envelope(_audio_message()))
    # Mapped events are safe by construction (MediaRef carries no bytes).
    assert_no_raw_audio(events)
    assert_no_raw_audio(events[0])
