"""Language-aware clarification strings (en / hi / mr).

The intake agent asks for missing info in the citizen's own language. The classifier
itself is language-agnostic (LLM) / keyword (en fallback); these are the fixed
clarification prompts the deterministic state machine emits. Unknown languages
fall back to English. Keys: ``describe`` (no usable complaint yet), ``taluka``
(location slot missing), ``when`` (timing/urgency follow-up).
"""

from __future__ import annotations

SUPPORTED = ("en", "hi", "mr")

QUESTIONS: dict[str, dict[str, str]] = {
    "en": {
        "describe": "Please describe your grievance in a sentence — what is the problem, and where is it?",
        "taluka": "Which area, taluka, or nearby landmark is this about?",
        "when": "Roughly when did this start, and how urgent is it?",
    },
    "hi": {
        "describe": "कृपया अपनी शिकायत एक वाक्य में बताएं — समस्या क्या है और कहाँ है?",
        "taluka": "यह किस क्षेत्र, तालुका या नज़दीकी स्थान के बारे में है?",
        "when": "यह लगभग कब शुरू हुआ, और यह कितना ज़रूरी है?",
    },
    "mr": {
        "describe": "कृपया आपली तक्रार एका वाक्यात सांगा — समस्या काय आहे आणि कुठे आहे?",
        "taluka": "हे कोणत्या भागाशी, तालुक्याशी किंवा जवळच्या ठिकाणाशी संबंधित आहे?",
        "when": "हे अंदाजे कधी सुरू झाले, आणि किती तातडीचे आहे?",
    },
}


def normalize_lang(code: str | None) -> str:
    """Map a BCP-47-ish code (e.g. 'mr-IN', 'HI', 'en_US') to a supported key."""
    if not code:
        return "en"
    base = code.strip().lower().replace("_", "-").split("-", 1)[0]
    return base if base in SUPPORTED else "en"


def tr(key: str, lang: str | None) -> str:
    """Return the clarification string for ``key`` in ``lang`` (English fallback)."""
    table = QUESTIONS.get(normalize_lang(lang), QUESTIONS["en"])
    return table.get(key, QUESTIONS["en"][key])


__all__ = ["SUPPORTED", "QUESTIONS", "normalize_lang", "tr"]
