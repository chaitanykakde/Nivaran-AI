"""WhatsApp channel adapter (PARKED for Part 2+).

Forward-compatible, normalized inbound adapter so WhatsApp can later plug into
the same intake pipeline used by Web/App without refactoring the API or
``packages/contracts``. Nothing here is wired into active Part 1 intake.

Public surface:

* ``map_whatsapp_webhook`` -- WhatsApp Cloud API webhook -> list[InboundEvent].
* ``transcribe_voice_note`` -- PARKED server-STT stub (raises NotImplementedError).
* ``validate_inbound`` / ``is_whatsapp_webhook`` -- webhook structural validation.
* ``assert_no_raw_audio`` -- zero-raw-audio / zero-inline-bytes guard.
"""

from __future__ import annotations

from .mapper import map_whatsapp_webhook, transcribe_voice_note
from .validator import assert_no_raw_audio, is_whatsapp_webhook, validate_inbound

__all__ = [
    "map_whatsapp_webhook",
    "transcribe_voice_note",
    "validate_inbound",
    "is_whatsapp_webhook",
    "assert_no_raw_audio",
]
