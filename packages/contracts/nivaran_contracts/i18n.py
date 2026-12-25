"""Language-aware clarification strings (en / hi / mr).

The intake agent asks for missing info in the citizen's own language. The classifier
itself is language-agnostic (LLM) / keyword (en fallback); these are the fixed
clarification prompts the deterministic state machine emits. Unknown languages
fall back to English. Keys: ``describe`` (no usable complaint yet), ``taluka``
(location slot missing), ``when`` (timing/urgency follow-up).
"""

from __future__ import annotations

import re

SUPPORTED = ("en", "hi", "mr")

QUESTIONS: dict[str, dict[str, str]] = {
    "en": {
        "describe": "Please describe your grievance in a sentence — what is the problem, and where is it?",
        "taluka": "Which taluka or area is this about? If there's a nearby landmark, add it.",
        "when": "Roughly when did this start, and how urgent is it?",
    },
    "hi": {
        "describe": "कृपया अपनी शिकायत एक वाक्य में बताएं — समस्या क्या है और कहाँ है?",
        "taluka": "यह किस तालुका या क्षेत्र की है? पास कोई पहचान-स्थान हो तो बताएं।",
        "when": "यह लगभग कब शुरू हुआ, और यह कितना ज़रूरी है?",
    },
    "mr": {
        # Natural, native-sounding Marathi. "तुमची" (conversational) + feminine
        # agreement for समस्या/तक्रार (…झाली/…तातडीची), and a locative taluka ask.
        "describe": "कृपया तुमची तक्रार एका वाक्यात सांगा — समस्या नेमकी काय आहे आणि ती कुठे आहे?",
        "taluka": "ही तक्रार कोणत्या तालुक्यातील किंवा भागातील आहे? जवळची एखादी खूण असल्यास सांगा.",
        "when": "ही समस्या अंदाजे केव्हा सुरू झाली आणि ती किती तातडीची आहे?",
    },
}


def normalize_lang(code: str | None) -> str:
    """Map a BCP-47-ish code (e.g. 'mr-IN', 'HI', 'en_US') to a supported key."""
    if not code:
        return "en"
    base = code.strip().lower().replace("_", "-").split("-", 1)[0]
    return base if base in SUPPORTED else "en"


#: Any Devanagari code point (used by hi/mr). Latin text skips script detection.
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")

#: Marathi-distinctive tokens (rarely written this way in Hindi). Used to tell
#: Marathi from Hindi when BOTH are in the Devanagari script.
_MR_MARKERS: tuple[str, ...] = (
    "आहे", "आहेत", "नाही", "नाहीत", "नये", "मध्ये", "तक्रार", "पाहिजे",
    "झाली", "झाले", "झालं", "येत", "केला", "केली", "कुठे", "काय", "तालुका",
    "रस्ता", "पाणी", "कचरा", "आम्ही", "तुम्ही", "माझ्या", "मला", "तुमच्या",
    "वीज", "नाली", "पथदिवा", "दिवा", "गळती", "उचलला", "बंद", "त्रास",
)
#: Hindi-distinctive tokens (rarely written this way in Marathi).
_HI_MARKERS: tuple[str, ...] = (
    "है", "हैं", "हूँ", "नहीं", "में", "और", "क्यों", "रहा", "रही", "गया",
    "गयी", "मेरा", "मेरी", "आपका", "सड़क", "पानी", "शिकायत", "कहाँ", "क्या",
    "हुआ", "कर", "को", "रहे",
)


def detect_lang(text: str | None, hint: str | None = None) -> str:
    """Best-effort language detection (en / hi / mr) for clarification replies.

    Strategy:
      * No Devanagari in the text  -> trust an explicit supported ``hint``
        (``mr``/``hi``/``en``), else fall back to English.
      * Devanagari present -> disambiguate Hindi vs Marathi by voting on
        distinctive markers; on a tie (or no markers) honor an explicit hi/mr
        hint, otherwise default to Marathi (this is a Maharashtra/Nanded system).

    ``hint`` is the citizen's declared ``language_code`` (may be ``None``). Detection
    never downgrades a usable signal: a Devanagari complaint is always hi or mr even
    if the client forgot to set a language.
    """
    base = normalize_lang(hint)  # "en" when hint is missing/unknown
    t = text or ""
    if not _DEVANAGARI_RE.search(t):
        return base
    mr_score = sum(t.count(m) for m in _MR_MARKERS)
    hi_score = sum(t.count(m) for m in _HI_MARKERS)
    if mr_score > hi_score:
        return "mr"
    if hi_score > mr_score:
        return "hi"
    return base if base in ("hi", "mr") else "mr"


def tr(key: str, lang: str | None) -> str:
    """Return the clarification string for ``key`` in ``lang`` (English fallback)."""
    table = QUESTIONS.get(normalize_lang(lang), QUESTIONS["en"])
    return table.get(key, QUESTIONS["en"][key])


__all__ = ["SUPPORTED", "QUESTIONS", "normalize_lang", "detect_lang", "tr"]
