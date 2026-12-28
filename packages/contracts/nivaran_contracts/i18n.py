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
        "google_gps_suggestion": "Check the map suggestion below and enter your incident address or a named landmark.",
        "gps_address_needed": "I saved the pin and prefilled the taluka. Add the street or a named nearby landmark below.",
        "gps_pin_imprecise": "I saved your approximate location. Add a street or landmark below, or share your location again for a more precise fix.",
        "no_grievance": "I’ve stopped this draft. You can describe a new issue whenever you need to.",
        "clarify_supply": "Which service has stopped? Please tell me what happened.",
        "ambiguous_taluka": "Which taluka is the actual incident in? Please choose one or share your location from the incident site.",
        "gps_taluka_conflict": "This GPS pin points to a different taluka. Enter the incident location manually or share a pin from the incident site.",
        "taluka_with_location_tools": "Which taluka is that landmark or address in? You can enter the taluka manually or share your current location if you are at the site.",
        "taluka_and_spot_with_location_tools": "Which taluka is the problem in, and what is the exact spot or a named landmark? You can also share your current location if you are at the site.",
        "ready_for_confirmation": "Please review your draft and confirm if the details are correct.",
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
        "google_gps_suggestion": "नीचे नक्शे का सुझाव देखें और घटना का पता या पास की किसी पहचान का नाम लिखें।",
        "gps_address_needed": "स्थान सहेज लिया है और तालुका भर दिया है। नीचे सड़क या नज़दीकी पहचान का नाम जोड़ें।",
        "gps_pin_imprecise": "आपका अनुमानित स्थान सहेज लिया है। नीचे सड़क या नज़दीकी पहचान लिखें, या सटीक स्थान के लिए फिर से साझा करें।",
        "no_grievance": "यह मसौदा रोक दिया है। कोई नई समस्या हो तो उसे बता सकते हैं।",
        "clarify_supply": "कौन-सी सेवा बंद है? कृपया बताएं क्या हुआ।",
        "ambiguous_taluka": "घटना किस तालुका में हुई है? कृपया एक तालुका चुनें या घटनास्थल से अपना स्थान साझा करें।",
        "gps_taluka_conflict": "यह GPS स्थान किसी दूसरे तालुका में है। घटना की जगह लिखें या घटनास्थल से स्थान साझा करें।",
        "taluka_with_location_tools": "यह पता या लैंडमार्क किस तालुका में है? तालुका लिखें या घटना की जगह पर हों तो अपना वर्तमान स्थान साझा करें।",
        "taluka_and_spot_with_location_tools": "समस्या किस तालुका में है और सटीक जगह या नज़दीकी लैंडमार्क का नाम क्या है? घटना की जगह पर हों तो अपना वर्तमान स्थान भी साझा कर सकते हैं।",
        "ready_for_confirmation": "कृपया मसौदा जाँचें और विवरण सही होने पर पुष्टि करें।",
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
        "google_gps_suggestion": "खाली नकाशाचा सुचवलेला पत्ता तपासा आणि घटनास्थळाचा पत्ता किंवा जवळची खूण लिहा.",
        "gps_address_needed": "ठिकाण जतन केले आणि तालुका भरला आहे. खाली रस्ता किंवा जवळच्या खुणेचे नाव जोडा.",
        "gps_pin_imprecise": "अंदाजे ठिकाण जतन केले आहे. खाली रस्ता किंवा खूण लिहा, किंवा अधिक अचूक ठिकाणासाठी पुन्हा स्थान शेअर करा.",
        "no_grievance": "हा मसुदा थांबवला आहे. नवीन समस्या असल्यास ती सांगू शकता.",
        "clarify_supply": "कोणती सेवा बंद आहे? कृपया काय झाले ते सांगा.",
        "ambiguous_taluka": "घटना नेमकी कोणत्या तालुक्यात आहे? एक तालुका निवडा किंवा घटनास्थळावरून स्थान शेअर करा.",
        "gps_taluka_conflict": "हे GPS स्थान वेगळ्या तालुक्यात आहे. घटनास्थळ लिहा किंवा घटनास्थळावरून स्थान शेअर करा.",
        "taluka_with_location_tools": "हा पत्ता किंवा खूण कोणत्या तालुक्यात आहे? तालुका लिहा किंवा घटनास्थळी असाल तर सध्याचे स्थान शेअर करा.",
        "taluka_and_spot_with_location_tools": "ही समस्या कोणत्या तालुक्यात आहे आणि नेमके ठिकाण किंवा जवळच्या खुणेचे नाव काय आहे? घटनास्थळी असाल तर सध्याचे स्थानही शेअर करू शकता.",
        "ready_for_confirmation": "कृपया मसुदा तपासा आणि तपशील बरोबर असल्यास पुष्टी करा.",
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
        "google_gps_suggestion": "Neeche map ka suggestion dekhein aur incident ka address ya nearby landmark likhein.",
        "gps_address_needed": "Pin save ho gaya aur taluka bhar diya hai. Neeche street ya paas ka landmark likhein.",
        "gps_pin_imprecise": "Approximate location save ho gayi. Neeche street ya landmark likhein, ya precise location ke liye dobara share karein.",
        "no_grievance": "Maine yeh draft rok diya hai. Koi nayi problem ho toh bata sakte hain.",
        "clarify_supply": "Kaunsi service band hai? Kya hua, bata sakte hain?",
        "ambiguous_taluka": "Incident actually kis taluka mein hai? Ek taluka chunein ya site se location share karein.",
        "gps_taluka_conflict": "Yeh GPS pin doosre taluka mein hai. Incident ki location likhein ya site se location share karein.",
        "taluka_with_location_tools": "Yeh landmark ya address kis taluka mein hai? Taluka likhein ya site par hain toh apni current location share karein.",
        "taluka_and_spot_with_location_tools": "Problem kis taluka mein hai, aur exact spot ya landmark ka naam kya hai? Site par hain toh current location bhi share kar sakte hain.",
        "ready_for_confirmation": "Draft dekh lijiye aur details sahi hain toh confirm karein.",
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
