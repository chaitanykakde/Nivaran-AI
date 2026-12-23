"""WhatsApp Cloud API inbound webhook -> normalized ``InboundEvent`` mapper.

PARKED for Part 2+. WhatsApp is NOT an active Part 1 intake channel; this module
exists so WhatsApp can later be plugged into the same intake pipeline used by
Web/App without refactoring the API or ``packages/contracts``.

Design rules honored here:

* **One normalized shape.** Every WhatsApp message becomes an ``InboundEvent``
  (``channel=WHATSAPP``) so downstream code never branches on channel.
* **Idempotency.** ``message_id`` is the WhatsApp message ``id`` (``wamid...``);
  ``InboundEvent.idempotency_key`` -> ``"WHATSAPP:<id>"`` dedups retried webhooks.
* **Zero raw audio / zero bytes.** Media (image/document/audio/voice) is mapped
  to a ``MediaRef`` referencing the WhatsApp *media id* only
  (``s3_key="whatsapp/<media_id>"``). No bytes are fetched or stored, ever.
* **Server-side STT is PARKED.** Audio/voice notes are NOT transcribed in Part 1.
  They map to ``text=None`` + ``transcript_source=SERVER_STT`` carrying only the
  media reference. ``transcribe_voice_note`` is an explicit parked stub.
* **Defensive.** Status-only callbacks (delivery/read receipts) and unknown
  message kinds are ignored; the mapper returns ``[]`` rather than raising.

Reference payload shape (WhatsApp Cloud API):

    {
      "object": "whatsapp_business_account",
      "entry": [{
        "id": "<WABA_ID>",
        "changes": [{
          "field": "messages",
          "value": {
            "messaging_product": "whatsapp",
            "metadata": {"display_phone_number": "...", "phone_number_id": "..."},
            "contacts": [{"wa_id": "9199...", "profile": {"name": "..."}}],
            "messages": [{
              "from": "9199...",
              "id": "wamid.HBg...",
              "timestamp": "1700000000",
              "type": "text",
              "text": {"body": "Street light not working near ward 5"}
            }]
          }
        }]
      }]
    }
"""

from __future__ import annotations

from typing import Any

from nivaran_contracts import (
    AuthContext,
    Channel,
    InboundEvent,
    MediaRef,
    TranscriptSource,
)

# WhatsApp message ``type`` values that carry a media id we can reference.
# Maps message type -> the payload sub-object key holding the media descriptor.
_MEDIA_TYPES: dict[str, str] = {
    "image": "image",
    "document": "document",
    "video": "video",
    "sticker": "sticker",
    "audio": "audio",
    "voice": "voice",  # Cloud API usually reports voice notes as type "audio"
}

# Audio-like message types: parked for server-side STT (never transcribed now).
_AUDIO_TYPES: frozenset[str] = frozenset({"audio", "voice"})


def transcribe_voice_note(media_id: str) -> None:
    """PARKED server-side STT hook (deferred to Part 2).

    Part 1 performs NO server-side transcription of WhatsApp audio/voice notes.
    This stub marks the exact seam where a future server-STT provider would be
    wired in. It intentionally raises so no caller silently assumes a transcript
    exists.

    Raises:
        NotImplementedError: always -- server-side STT is deferred to Part 2.
    """
    raise NotImplementedError("server-side STT deferred to Part 2")


def map_whatsapp_webhook(payload: dict) -> list[InboundEvent]:
    """Map a WhatsApp Cloud API inbound webhook into ``InboundEvent`` objects.

    A single webhook can carry many messages across
    ``entry[].changes[].value.messages[]``; each becomes one ``InboundEvent``.

    Status-only callbacks (``value.statuses``), empty/malformed change values,
    and unknown message kinds are skipped defensively. Returns ``[]`` when the
    webhook carries no mappable messages.
    """
    if not isinstance(payload, dict):
        return []

    events: list[InboundEvent] = []
    for entry in _as_list(payload.get("entry")):
        if not isinstance(entry, dict):
            continue
        for change in _as_list(entry.get("changes")):
            if not isinstance(change, dict):
                continue
            value = change.get("value")
            if not isinstance(value, dict):
                continue
            # Delivery/read receipts carry 'statuses', never 'messages' -> ignore.
            messages = value.get("messages")
            if not isinstance(messages, list):
                continue
            for message in messages:
                event = _map_message(message)
                if event is not None:
                    events.append(event)
    return events


# --- internals ------------------------------------------------------------


def _map_message(message: Any) -> InboundEvent | None:
    """Map one WhatsApp message object to an ``InboundEvent`` (or ``None``)."""
    if not isinstance(message, dict):
        return None

    message_id = message.get("id")
    if not message_id or not isinstance(message_id, str):
        # Without a stable id we cannot dedup; drop defensively.
        return None

    msg_type = message.get("type")
    language_code = _extract_language(message)

    text: str | None = None
    transcript_source = TranscriptSource.CLIENT_STT
    media_refs: list[MediaRef] = []

    if msg_type == "text":
        text = _get_str(message.get("text"), "body")

    elif msg_type in _AUDIO_TYPES:
        # PARKED: audio/voice is NEVER transcribed in Part 1. Carry the media
        # reference only; mark the source as SERVER_STT so downstream knows a
        # (future) server transcription step is owed, and leave text=None.
        transcript_source = TranscriptSource.SERVER_STT
        ref = _media_ref(message, msg_type)
        if ref is not None:
            media_refs.append(ref)

    elif msg_type in _MEDIA_TYPES:
        # Image / document / video / sticker: reference by media id, keep any
        # human-written caption as the text.
        ref = _media_ref(message, msg_type)
        if ref is not None:
            media_refs.append(ref)
        text = _get_str(message.get(msg_type), "caption")

    else:
        # Unknown / unsupported kind (location, contacts, reaction, button...).
        # Parked: not part of Part 1 intake. Skip rather than raise.
        return None

    return InboundEvent(
        channel=Channel.WHATSAPP,
        message_id=message_id,
        text=text,
        transcript_source=transcript_source,
        language_code=language_code,
        media_refs=media_refs,
        auth_context=AuthContext(),  # WhatsApp sender is a guest in Part 1.
    )


def _media_ref(message: dict, msg_type: str) -> MediaRef | None:
    """Build a bytes-free ``MediaRef`` from a WhatsApp media descriptor.

    References the WhatsApp media id only (``s3_key="whatsapp/<media_id>"``);
    no bytes are ever carried. Returns ``None`` if no media id is present.
    """
    descriptor = message.get(msg_type)
    if not isinstance(descriptor, dict):
        return None
    media_id = descriptor.get("id")
    if not media_id or not isinstance(media_id, str):
        return None
    mime_type = descriptor.get("mime_type")
    if not isinstance(mime_type, str) or not mime_type:
        mime_type = "application/octet-stream"
    return MediaRef(
        s3_key=f"whatsapp/{media_id}",
        media_type=mime_type,
        has_exif_gps=False,
    )


def _extract_language(message: dict) -> str | None:
    """Best-effort ISO language hint (e.g. from an interactive/text payload)."""
    for container_key in ("text",):
        container = message.get(container_key)
        if isinstance(container, dict):
            lang = container.get("language")
            if isinstance(lang, str) and lang:
                return lang
    lang = message.get("language")
    return lang if isinstance(lang, str) and lang else None


def _get_str(container: Any, key: str) -> str | None:
    if isinstance(container, dict):
        value = container.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


__all__ = [
    "map_whatsapp_webhook",
    "transcribe_voice_note",
]
