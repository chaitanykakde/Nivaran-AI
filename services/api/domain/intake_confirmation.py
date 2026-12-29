"""Conservative consent gate for a final conversational turn."""
import re
import unicodedata

# Match complete affirmative turns. Unknown words, negative clauses, and
# edits leave the decision to another turn rather than inferring consent.
_ACK = r"(?:yes|yeah|yep|sure|हाँ|हां|हा|जी हाँ|जी हां|हो|होय|haan|han|ha|ho|hoy)"
_FILLER = r"(?:ok|okay|alright|please|ठीक है|ठीक आहे|कृपया|theek hai)"
_EN_TARGET = r"(?:it|(?:(?:my|this|the) )?(?:complaint|grievance|report|request|draft|case))"
_LOCAL_TARGET = r"(?:(?:मेरी|मेरा|माझी|माझा|इस|ही|हे|meri|mera|majhi|majha) )?(?:शिकायत|तक्रार|तकरार|अर्ज|रिक्वेस्ट|shikayat|takrar|complaint|grievance|request|report)"
_LOCAL_ACTION = r"(?:दर्ज|सबमिट|सबमीट|फाइल|फ़ाइल|कन्फर्म|कन्फर्म्|confirm|submit|file|darj|nond) (?:कीजिए|कीजिये|कर दीजिए|कर दीजिये|कर दिजिए|कर दें|कर दो|कर सकते हैं|कर सकते है|करा|करून द्या|करून टाका|kar dijiye|kar dijiye ga|kar do|kar de|kar sakte hai|kar sakte hain|kara|karun dya)|नोंदवा|नोंद करा|दाखल करा|nondva|dakhal kara"
_APPROVAL = re.compile(
    rf"(?:{_FILLER} )*(?:{_ACK} )*(?:{_FILLER} )*"
    rf"(?:(?:(?:go ahead and|you can|i confirm you can) )?(?:file|submit|lodge|register|confirm) {_EN_TARGET}"
    rf"|i (?:confirm|approve)(?: {_EN_TARGET})?"
    rf"|(?:आप|aap|ap) {_LOCAL_TARGET} (?:{_LOCAL_ACTION})"
    rf"|(?:{_LOCAL_TARGET} )?(?:{_LOCAL_ACTION}))"
    rf"(?: (?:please|thanks|thank you|जी))?"
)
_SHORT_APPROVAL = re.compile(rf"(?:{_FILLER} )*(?:{_ACK})(?: (?:{_ACK}|{_FILLER}))*")

REVIEW = {
    "en": ("Draft", "Location", "Should I file this grievance? You can answer in your own words or use the Confirm button."),
    "hi": ("शिकायत का मसौदा", "स्थान", "क्या मैं यह शिकायत दर्ज कर दूँ? आप अपने शब्दों में जवाब दे सकते हैं, या पुष्टि का बटन दबा सकते हैं।"),
    "hinglish": ("Shikayat ka draft", "Jagah", "Kya main yeh shikayat darj kar doon? Haan bol sakte hain, ya Confirm button daba sakte hain."),
    "mr": ("तक्रारीचा मसुदा", "ठिकाण", "मी ही तक्रार नोंदवू का? तुमच्या शब्दांत उत्तर द्या किंवा पुष्टीचे बटण दाबा."),
}
FILED = {"en": "Your grievance was filed. Tracking number",
         "hi": "आपकी शिकायत दर्ज हो गई है। शिकायत क्रमांक",
         "hinglish": "Aapki shikayat darj ho gayi hai. Tracking number",
         "mr": "तुमची तक्रार नोंदवली आहे. तक्रार क्रमांक"}


def citizen_approved(text: str) -> bool:
    normalized = unicodedata.normalize("NFC", text).casefold().strip()
    normalized = normalized.translate({ord("\u200c"): None, ord("\u200d"): None})
    if any(mark in normalized for mark in ("?", "？")):
        return False
    normalized = re.sub(r"[,，।.!]+", " ", normalized)
    normalized = " ".join(normalized.split())
    return len(normalized) <= 180 and bool(
        _SHORT_APPROVAL.fullmatch(normalized) or _APPROVAL.fullmatch(normalized)
    )


def approval_language(text: str, recent: str | None) -> str:
    words = set(re.findall(r"[^\s,।.!?]+", text.casefold()))
    if words & {"हो", "होय", "माझी", "माझा", "नोंदवा", "करा", "द्या"}:
        return "mr"
    if words & {"हाँ", "हां", "मेरी", "मेरा", "शिकायत", "कीजिए", "दीजिए"}:
        return "hi"
    if words & {"haan", "meri", "shikayat", "dijiye"}:
        return "hinglish"
    if words & {"file", "submit", "lodge", "register"} and words & {"my", "the", "this", "it"}:
        return "en"
    return recent or "en"


def review_message(card, lang: str) -> str:
    draft_label, location_label, question = REVIEW.get(lang, REVIEW["en"])
    summary = card.scrubbed_summary or card.category_label
    place = ", ".join(dict.fromkeys(filter(None, (
        card.address or card.broad_location_locality,
        card.nearby_landmark, card.broad_location_taluka,
    ))))
    return " ".join(part for part in (
        f"{draft_label}: {summary}." if summary else "",
        f"{location_label}: {place}." if place else "",
        question,
    ) if part)
