"""Validation & safety guards for WhatsApp Cloud API inbound webhooks.

PARKED for Part 2+. Part 1 ships this so the WhatsApp channel can later be
plugged in without reshaping the API or contracts. These helpers are pure,
offline, and side-effect free.

Two jobs:

1. ``validate_inbound`` / ``is_whatsapp_webhook`` -- structural validation of a
   raw WhatsApp Cloud API webhook envelope.
2. ``assert_no_raw_audio`` -- enforces the project-wide *zero raw audio* rule:
   an inbound payload (or a mapped event) must never carry inline media bytes
   or base64 blobs. WhatsApp audio/voice is referenced by media id only; the
   bytes are never fetched or stored in Part 1.
"""

from __future__ import annotations

from typing import Any

# WhatsApp Cloud API webhooks always declare this top-level object type.
_EXPECTED_OBJECT = "whatsapp_business_account"

# Field names that would indicate inline media bytes slipped into a payload.
# The zero-raw-audio rule forbids all of these anywhere in an inbound payload.
_FORBIDDEN_BYTE_KEYS = frozenset(
    {"bytes", "data", "base64", "b64", "content", "audio_data", "raw", "blob"}
)


def is_whatsapp_webhook(payload: Any) -> bool:
    """Return True if ``payload`` looks like a WhatsApp Cloud API webhook.

    Cheap, non-raising shape check (``object == 'whatsapp_business_account'``
    with an ``entry`` list). Use ``validate_inbound`` for strict validation.
    """
    return (
        isinstance(payload, dict)
        and payload.get("object") == _EXPECTED_OBJECT
        and isinstance(payload.get("entry"), list)
    )


def validate_inbound(payload: Any) -> None:
    """Strictly validate a WhatsApp inbound webhook envelope.

    Raises ``ValueError`` with a clear message on any malformed payload:
    non-dict, missing/incorrect ``object``, missing or non-list ``entry``, or
    an ``entry`` item without a list ``changes``. Status-only webhooks are
    structurally valid (they carry ``changes``) and do NOT raise here --
    the mapper simply yields no events for them.
    """
    if not isinstance(payload, dict):
        raise ValueError("WhatsApp webhook must be a JSON object (dict).")

    obj = payload.get("object")
    if obj is None:
        raise ValueError("WhatsApp webhook missing required 'object' field.")
    if obj != _EXPECTED_OBJECT:
        raise ValueError(
            f"Unexpected webhook 'object': {obj!r} "
            f"(expected {_EXPECTED_OBJECT!r})."
        )

    entry = payload.get("entry")
    if entry is None:
        raise ValueError("WhatsApp webhook missing required 'entry' field.")
    if not isinstance(entry, list):
        raise ValueError("WhatsApp webhook 'entry' must be a list.")

    for i, item in enumerate(entry):
        if not isinstance(item, dict):
            raise ValueError(f"WhatsApp webhook entry[{i}] must be an object.")
        changes = item.get("changes")
        if changes is None:
            raise ValueError(f"WhatsApp webhook entry[{i}] missing 'changes'.")
        if not isinstance(changes, list):
            raise ValueError(f"WhatsApp webhook entry[{i}].changes must be a list.")

    # Enforce the zero-raw-audio rule on the raw envelope up front.
    assert_no_raw_audio(payload)


def assert_no_raw_audio(event_or_payload: Any) -> None:
    """Enforce the zero-raw-audio / zero-inline-bytes rule.

    Recursively scans a raw webhook dict (or any nested structure) for inline
    media byte fields (``bytes``, ``data``, ``base64``, ...). WhatsApp media is
    only ever referenced by media id; raw bytes must never enter the backend.

    A mapped ``InboundEvent`` (or a list of them) is always safe by construction
    -- ``MediaRef`` carries only an S3-style key and MIME type -- so those pass
    through without inspection.

    Raises ``ValueError`` if an inline-bytes field with a non-empty value is
    found.
    """
    # Mapped InboundEvent(s) are safe by construction: MediaRef holds no bytes.
    if _is_inbound_event(event_or_payload):
        return
    if isinstance(event_or_payload, (list, tuple)) and all(
        _is_inbound_event(e) for e in event_or_payload
    ):
        return

    _scan_for_bytes(event_or_payload, path="payload")


# --- internals ------------------------------------------------------------


def _is_inbound_event(obj: Any) -> bool:
    # Duck-typed to avoid a hard import cycle; InboundEvent exposes this prop.
    return hasattr(obj, "idempotency_key") and hasattr(obj, "media_refs")


def _scan_for_bytes(node: Any, path: str) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if (
                isinstance(key, str)
                and key.lower() in _FORBIDDEN_BYTE_KEYS
                and _looks_like_inline_bytes(value)
            ):
                raise ValueError(
                    f"Zero-raw-audio violation: inline media bytes found at "
                    f"{path}.{key}. WhatsApp media must be referenced by id only."
                )
            _scan_for_bytes(value, f"{path}.{key}")
    elif isinstance(node, (list, tuple)):
        for i, value in enumerate(node):
            _scan_for_bytes(value, f"{path}[{i}]")


def _looks_like_inline_bytes(value: Any) -> bool:
    """Treat raw bytes, or a non-trivial string/list under a forbidden key, as
    inline media. Empty / falsy values are ignored (harmless)."""
    if isinstance(value, (bytes, bytearray)):
        return len(value) > 0
    if isinstance(value, str):
        return len(value) > 0
    if isinstance(value, list):
        return len(value) > 0
    return False


__all__ = [
    "is_whatsapp_webhook",
    "validate_inbound",
    "assert_no_raw_audio",
]
