"""Language-aware clarification strings (en / hi / mr).

The intake agent asks for missing info in the citizen's own language. The classifier
itself is language-agnostic (LLM) / keyword (en fallback); these are the fixed
clarification prompts the deterministic state machine emits. Unknown languages
fall back to English. Keys: ``describe`` (no usable complaint yet), ``taluka``
(location slot missing), ``when`` (timing/urgency follow-up).
"""

from __future__ import annotations

import re

SUPPORTED = ("en", "hi", "mr", "hinglish")

QUESTIONS: dict[str, dict[str, str]] = {
    "en": {
        "location_review": "Review your draft and submit it so an officer can help identify the exact location.",
        "describe": "Please describe your grievance in a sentence — what is the problem, and where is it?",
        "taluka": "Which taluka or area is this about?",
        "exact_place": "What is the exact place — the road, bus stand, apartment, area, or block?",
        "when": "Roughly when did this start, and how urgent is it?",
        "resolution_feedback": (
            "This sounds like the issue may already be resolved. Do you want to confirm "
            "closure on an existing #GRV receipt, or report a new or recurring problem?"
        ),
        "status_inquiry": "Please share your #GRV receipt id if you want a status update.",
        "unmapped_takeaway": (
            "Your complaint is filed. A triage officer will map the area using the landmark you gave."
        ),
    },
    "hi": {
        "location_review": "मसौदा जाँचकर जमा करें। एक अधिकारी सही स्थान की पहचान करने में मदद करेंगे।",
        "describe": "कृपया अपनी शिकायत एक वाक्य में बताएं — समस्या क्या है और कहाँ है?",
        "taluka": "यह किस तालुका या क्षेत्र की है?",
        "exact_place": "सटीक जगह क्या है — सड़क, बस स्टैंड, इमारत, इलाका या ब्लॉक?",
        "when": "यह लगभग कब शुरू हुआ, और यह कितना ज़रूरी है?",
        "resolution_feedback": (
            "लगता है समस्या पहले ही ठीक हो चुकी है। क्या आप किसी मौजूदा #GRV रसीद पर बंद करने की पुष्टि "
            "करना चाहते हैं, या नई/दोबारा समस्या दर्ज करना चाहते हैं?"
        ),
        "status_inquiry": "स्थिति जानने के लिए कृपया अपना #GRV रसीद नंबर बताएं।",
        "unmapped_takeaway": (
            "आपकी शिकायत दर्ज हो गई है। एक ट्राइएज अधिकारी आपके बताए लैंडमार्क से क्षेत्र मैप करेगा।"
        ),
    },
    "mr": {
        "location_review": "मसुदा तपासून सादर करा. नेमके ठिकाण शोधण्यासाठी अधिकारी मदत करतील.",
        # Natural, native-sounding Marathi. "तुमची" (conversational) + feminine
        # agreement for समस्या/तक्रार (…झाली/…तातडीची), and a locative taluka ask.
        "describe": "कृपया तुमची तक्रार एका वाक्यात सांगा — समस्या नेमकी काय आहे आणि ती कुठे आहे?",
        "taluka": "ही तक्रार कोणत्या तालुक्यातील किंवा भागातील आहे?",
        "exact_place": "नेमके ठिकाण कोणते — रस्ता, बस स्थानक, इमारत, भाग किंवा ब्लॉक?",
        "when": "ही समस्या अंदाजे केव्हा सुरू झाली आणि ती किती तातडीची आहे?",
        "resolution_feedback": (
            "असे दिसते की समस्या आधीच सुटली आहे. तुम्हाला विद्यमान #GRV पावतीवर बंद करण्याची खात्री "
            "करायची आहे, की नवीन/पुन्हा उद्भवलेली समस्या नोंदवायची आहे?"
        ),
        "status_inquiry": "स्थिती जाणून घेण्यासाठी कृपया तुमचा #GRV पावती क्रमांक सांगा.",
        "unmapped_takeaway": (
            "तुमची तक्रार नोंदवली आहे. ट्रायज अधिकारी तुम्ही दिलेल्या खूणेवरून भाग निश्चित करेल."
        ),
    },
    "hinglish": {
        "describe": "Please describe your grievance in a sentence — problem kya hai, aur kahan hai?",
        "taluka": "Yeh kis taluka ya area ki baat hai?",
        "exact_place": "Exact place kya hai — road, bus stand, apartment, area, ya block?",
        "when": "Yeh roughly kab start hua, aur kitna urgent hai?",
        "resolution_feedback": (
            "Lagta hai issue already resolve ho gaya hai. Kya aap existing #GRV receipt par "
            "closure confirm karna chahte ho, ya naya/recurring problem report karna hai?"
        ),
        "status_inquiry": "Status ke liye please apna #GRV receipt id share karein.",
        "unmapped_takeaway": (
            "Aapki complaint file ho gayi hai. Triage officer aapke landmark se area map karega."
        ),
    },
}


def normalize_lang(code: str | None) -> str:
    """Map a BCP-47-ish code (e.g. 'mr-IN', 'HI', 'en_US') to a supported key."""
    if not code:
        return "en"
    base = code.strip().lower().replace("_", "-").split("-", 1)[0]
    if base in {"hinglish", "hi-latn", "mr-latn"}:
        return "hinglish"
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
_HINGLISH_MARKERS: tuple[str, ...] = (
    "paani", "pani", "ho raha", "nahi aa", "aa gaya", "kya", "nahi",
    "mein", "hai", "gaya", "theek", "band hai", " aa raha",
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
        if base == "hinglish" or _looks_hinglish(t):
            return "hinglish" if base in ("en", "hinglish") else base
        return base if base != "hinglish" else "en"
    mr_score = sum(t.count(m) for m in _MR_MARKERS)
    hi_score = sum(t.count(m) for m in _HI_MARKERS)
    if mr_score > hi_score:
        return "mr"
    if hi_score > mr_score:
        return "hi"
    return base if base in ("hi", "mr") else "mr"


def _looks_hinglish(text: str) -> bool:
    lowered = f" {text.lower()} "
    hits = sum(1 for marker in _HINGLISH_MARKERS if marker in lowered)
    return hits >= 2


def detect_intake_language(text: str | None, hint: str | None = None) -> str:
    """Citizen language for audit: en / hi / mr / hinglish."""
    return detect_lang(text, hint)


def tr(key: str, lang: str | None) -> str:
    """Return the clarification string for ``key`` in ``lang`` (English fallback)."""
    table = QUESTIONS.get(normalize_lang(lang), QUESTIONS["en"])
    return table.get(key, QUESTIONS["en"][key])


__all__ = [
    "SUPPORTED", "QUESTIONS", "normalize_lang", "detect_lang",
    "detect_intake_language", "tr",
]
