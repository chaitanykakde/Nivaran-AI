"""Deterministic pre-LLM input validation.

Rejects trivial / insufficient input (greetings, too-short, no real words) BEFORE
any LLM call, so API credits are not burned on junk like "hi"/"hey"/"test".
Shared by the API intake, the /analyze endpoint, and the agent (defense in depth).
"""

from __future__ import annotations

import re

MIN_CHARS = 5

# Low-value filler tokens — text made up ONLY of these is treated as junk.
_TRIVIAL = frozenset({
    "hi", "hii", "hiii", "hey", "heyy", "hello", "helo", "hlo", "yo", "hola",
    "ok", "okay", "kk", "na", "none", "nil", "null", "test", "testing", "tst",
    "asdf", "qwerty", "hmm", "hm", "thanks", "thank", "thankyou", "ping", "yes",
    "namaste", "namaskar", "good", "morning", "sir", "madam", "pls", "plz", "hey there",
    # Hindi / Marathi greetings & fillers (Devanagari) — junk if the text is only these.
    "नमस्कार", "नमस्ते", "हाय", "हॅलो", "हॅल्लो", "हॅलो", "हेलो", "धन्यवाद",
    "ठीक", "ठीके", "हो", "नाही", "होय", "ओके", "सर", "मॅडम", "कृपया",
})

#: Letter-words (len>=2) in any script (keeps mr/hi/en support via the UNICODE flag).
_WORD_RE = re.compile(r"[^\W\d_]{2,}", re.UNICODE)


def validate_complaint_text(text: str | None) -> tuple[bool, str | None]:
    """Return (is_valid, reason). Rejects only genuine junk so real short
    complaints (e.g. "water leak", "no streetlight") still pass; blocks empties,
    very short input, and text made up entirely of greeting/filler words."""
    t = (text or "").strip()
    if not t:
        return False, "empty"
    # Whole-string greeting match (robust for scripts like Devanagari where combining
    # marks break word tokenisation, e.g. "नमस्कार").
    if t.lower() in _TRIVIAL:
        return False, "greeting_or_trivial"
    if len(t) < MIN_CHARS:
        return False, "too_short"
    words = _WORD_RE.findall(t)
    if not words:
        return False, "no_meaningful_words"
    if all(w.lower() in _TRIVIAL for w in words):
        return False, "greeting_or_trivial"
    return True, None


#: Friendly message to return to the client on invalid input.
INVALID_INPUT_MESSAGE = (
    "Invalid input — please describe your grievance in a full sentence "
    "(what the problem is and where)."
)

#: In-chat clarification asked when there is no usable description yet (no LLM call made).
NEEDS_DESCRIPTION_PROMPT = (
    "Please describe your grievance in a sentence — what is the problem, and where is it?"
)


__all__ = [
    "validate_complaint_text",
    "INVALID_INPUT_MESSAGE",
    "NEEDS_DESCRIPTION_PROMPT",
    "MIN_CHARS",
]
