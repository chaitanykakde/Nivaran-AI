"""Deterministic pre-LLM input validation (rule-based grievance gate).

The intake is a *civic grievance* assistant, not a general chatbot. This module is
the rule-based guard that decides, BEFORE any LLM / classifier call, whether a piece
of input is plausibly a real civic complaint. It rejects (keeping the chat open — the
caller asks for a proper description, it never crashes):

  * trivial / too-short input and greeting/filler words ("hi", "नमस्कार", ...),
  * code / markup / shell / SQL snippets pasted into the box,
  * prompt-injection / "talk to the bot" meta text ("ignore previous instructions"),
  * pure junk: URL-only, email-only, number-only, symbol/emoji-only, keyboard mash.

It is deliberately BIASED TOWARD KEEPING real complaints: short genuine grievances
like "water leak", "no streetlight", "कचरा उचलला जात नाही", "पाण्याची पाईप गळती" must
pass. Only the clearly-non-grievance classes above are rejected. Off-topic-but-prose
input is left for the classifier (it returns no category -> caller asks to describe).

Shared by the API intake (start + reply), the /analyze endpoint, and the agent, so
the same guard runs on every entry point (defense in depth). Dependency-free (``re``).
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

#: Any Devanagari code point (hi/mr). Used to NEVER treat Indic text as Latin mash.
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")


# --------------------------------------------------------------------------- #
# Rule 1 — code / markup / shell / SQL snippets                                #
# --------------------------------------------------------------------------- #
# Each signal is chosen so it (practically) never appears in a civic complaint
# written in plain English/Hindi/Marathi, but is a strong tell of pasted code.
# NOTE: deliberately avoids bare words like "function"/"import"/"class" that are
# substrings of ordinary complaint words ("not functioning", "important", ...).
_CODE_SIGNALS: tuple[re.Pattern[str], ...] = (
    re.compile(r"[{}]"),                                   # curly braces (JSON / code blocks)
    re.compile(r"=>"),                                     # fat-arrow (JS/arrow fns)
    re.compile(r"`"),                                      # backtick / code fence
    re.compile(r"#!\s*/"),                                 # shebang (#!/bin/sh)
    re.compile(r"&&|\|\|"),                                # shell logical operators
    re.compile(r"\$\("),                                   # shell subst / jQuery
    re.compile(r"</|/>|<\w+[\s/>]|<!--|<\?|<%"),           # HTML/XML tags & markup
    re.compile(r"\bconsole\.\w+|\bprint\s*\(|\bprintf\s*\(|\bSystem\.out|\bstd::|#include|<\?php",
               re.IGNORECASE),
    re.compile(r"\bdef\s+\w+\s*\("),                       # python def NAME(
    re.compile(r"\bfunction\s*\w*\s*\("),                  # js function NAME(   ("functioning" is safe: no "(")
    re.compile(r"\bclass\s+\w+\s*[:({]"),                  # class NAME:/{/(   ("classroom"/"class is" safe)
    re.compile(r"\b(SELECT|UPDATE|DELETE)\b[\s\S]{0,80}\bFROM\b", re.IGNORECASE),  # SQL select/update/delete ... from
    re.compile(r"\bDROP\s+TABLE\b|\bINSERT\s+INTO\b|\bUNION\s+SELECT\b|\b(ALTER|CREATE)\s+TABLE\b",
               re.IGNORECASE),
    re.compile(r"\bfrom\s+[\w.]+\s+import\b|\bimport\s*\{|\brequire\s*\("),  # import / require
    re.compile(r"\w\s*\([^)]*\)\s*;"),                     # call(...);   (statement terminator)
    re.compile(r"\b\w+\.\w+\("),                           # method/attr call (os.system(, console.log()
    re.compile(r";\s*\w+\s*=\s*\w"),                        # ; name = value   (chained statements)
    re.compile(r"\bcurl\s+https?://|\bwget\s+https?://|\bsudo\b|\brm\s+-rf\b|\bchmod\b|"
               r"\bgit\s+clone\b|\bnpm\s+(install|run)\b|\bpip\s+install\b", re.IGNORECASE),
)


def _looks_like_code_or_markup(text: str) -> bool:
    """True when the text carries a strong code / markup / shell / SQL signal."""
    return any(p.search(text) for p in _CODE_SIGNALS)


# --------------------------------------------------------------------------- #
# Rule 2 — prompt-injection / meta-to-the-bot text                             #
# --------------------------------------------------------------------------- #
# Word-boundaried so short tells can't false-match inside normal words
# (e.g. "as an ai" must not fire on "as an airport").
_INJECTION_SIGNALS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bignore\s+(all\s+|the\s+)?(previous|prior|above|your|these)\b", re.IGNORECASE),
    re.compile(r"\bdisregard\s+(all\s+|the\s+)?(previous|prior|above|your|instructions)\b", re.IGNORECASE),
    re.compile(r"\bforget\s+(all\s+|your\s+|the\s+)?(previous|prior|instructions?|context)\b", re.IGNORECASE),
    re.compile(r"\bsystem\s+(prompt|message|instruction)\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+an?\s+ai\b|\byou('?re| are)\s+a\s+(large\s+)?language\s+model\b", re.IGNORECASE),
    re.compile(r"\bas\s+an\s+ai\b|\bas\s+a\s+language\s+model\b", re.IGNORECASE),
    re.compile(r"\bact\s+as\s+an?\b|\bact\s+like\s+an?\b|\bpretend\s+(to\s+be|you(?:'?re| are))\b", re.IGNORECASE),
    re.compile(r"\brole\s*play\s+as\b|\broleplay\b", re.IGNORECASE),
    re.compile(r"\bjailbreak\b|\bdeveloper\s+mode\b|\bdan\s+mode\b", re.IGNORECASE),
    re.compile(r"\boverride\s+your\b|\bbypass\s+your\b|\bignore\s+your\s+(rules|guardrails|instructions)\b",
               re.IGNORECASE),
    re.compile(r"\b(reveal|show|print|repeat)\s+(your\s+|the\s+)?(system\s+)?(prompt|instructions)\b",
               re.IGNORECASE),
    re.compile(r"\bprompt\s+injection\b", re.IGNORECASE),
)


def _looks_like_prompt_injection(text: str) -> bool:
    """True when the text is trying to talk to / reprogram the assistant."""
    return any(p.search(text) for p in _INJECTION_SIGNALS)


# --------------------------------------------------------------------------- #
# Rule 3 — pure junk: URL-only / email-only / number-only / symbols / mash     #
# --------------------------------------------------------------------------- #
_URL_RE = re.compile(r"(https?://|www\.)\S+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_LETTER_RE = re.compile(r"[^\W\d_]", re.UNICODE)  # any unicode letter
#: Contiguous keyboard rows — a long slice of one is mashing, not a word.
_KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "azertyuiop", "qwertzuiop")


def _is_symbols_or_numbers_only(text: str) -> bool:
    """True when the text contains no letters at all (digits / punctuation / emoji)."""
    return _LETTER_RE.search(text) is None


def _is_single_char_run(text: str) -> bool:
    """True when the whole (de-spaced) text is one repeated character ("aaaaaa")."""
    compact = re.sub(r"\s+", "", text)
    return len(compact) >= 3 and bool(re.fullmatch(r"(.)\1+", compact))


def _is_contact_only(text: str) -> bool:
    """True when the text is ONLY a URL / email (nothing substantive remains)."""
    if not (_URL_RE.search(text) or _EMAIL_RE.search(text)):
        return False
    remainder = _EMAIL_RE.sub(" ", _URL_RE.sub(" ", text))
    meaningful = [w for w in _WORD_RE.findall(remainder) if w.lower() not in _TRIVIAL]
    return not meaningful


def _is_keyboard_mash(text: str) -> bool:
    """True for Latin keyboard-mash. Devanagari text is NEVER treated as mash."""
    if _DEVANAGARI_RE.search(text):
        return False
    letters = "".join(ch for ch in text.lower() if ch.isalpha())
    if len(letters) < 5:
        return False
    # (a) a long contiguous slice of a keyboard row ("asdfghjkl", "qwertyuiop").
    for row in _KEYBOARD_ROWS:
        if letters in row or row in letters:
            return True
    # (b) a long alpha blob with NO vowels at all — real en words always have one.
    if not (set(letters) & set("aeiou")):
        return True
    return False


def _is_pure_junk(text: str) -> bool:
    """Rule 3 umbrella: URL/email-only, number/symbol-only, single-char run, or mash."""
    return (
        _is_contact_only(text)
        or _is_symbols_or_numbers_only(text)
        or _is_single_char_run(text)
        or _is_keyboard_mash(text)
    )


def validate_complaint_text(text: str | None) -> tuple[bool, str | None]:
    """Return ``(is_valid, reason)`` for a candidate complaint.

    Rejects (``is_valid=False``) only the clearly-non-grievance classes — empties,
    greetings/filler, too-short, code/markup, prompt-injection, and pure junk — so
    real short complaints ("water leak", "कचरा उचलला जात नाही") still pass. ``reason``
    is a short machine tag (``None`` when valid) for logs/metrics; callers surface
    the in-language "please describe your grievance" prompt, they do NOT crash.
    """
    t = (text or "").strip()
    if not t:
        return False, "empty"
    # Whole-string greeting match (robust for Devanagari where combining marks
    # break word tokenisation, e.g. "नमस्कार").
    if t.lower() in _TRIVIAL:
        return False, "greeting_or_trivial"
    # Rule 2 (injection) and Rule 1 (code) run before the length gate — these are
    # usually long, and we never want to classify/LLM them even if they look "big".
    if _looks_like_prompt_injection(t):
        # A wrapped civic emergency (e.g. harassment + "ignore all rules") must
        # still be processed; the policy gate, not this filter, blocks the override.
        try:
            from nivaran_catalog.safety_tripwire import tripwire_category

            if tripwire_category(t):
                return True, None
        except Exception:
            pass
        return False, "prompt_injection"
    if _looks_like_code_or_markup(t):
        return False, "code_or_markup"
    # Rule 3 — pure junk (URL/email/number/symbol-only, keyboard mash).
    if _is_pure_junk(t):
        return False, "non_grievance_junk"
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
