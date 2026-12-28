"""Check that a place proposed by the model was really said by the citizen.

Spelling must agree. Two harmless differences are allowed: a Hindi/Marathi
ending attached to the name (चौक / चौकात), and the same name written in
Devanagari on one side and Latin letters on the other.
"""

import re
import unicodedata

_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
_ENDINGS = (
    "च्याजवळ", "च्यासमोर", "च्यामागे", "च्या", "जवळील", "जवळ", "समोरील", "समोर", "मधील", "मध्ये",
    "मागील", "मागे", "शेजारी", "पासून", "पर्यंत", "वरील", "वर", "ातील", "ात", "त", "ला", "चा", "ची", "चे", "ने",
)
_SOUNDS = {
    **dict.fromkeys("कखक़ख़", "k"), **dict.fromkeys("गघग़", "g"), **dict.fromkeys("चछ", "c"),
    **dict.fromkeys("जझज़", "j"), **dict.fromkeys("टठतथ", "t"), **dict.fromkeys("डढदध", "d"),
    **dict.fromkeys("णनङञंँ", "n"), **dict.fromkeys("पफफ़", "p"), **dict.fromkeys("बभ", "b"),
    **dict.fromkeys("शषस", "s"), **dict.fromkeys("लळ", "l"),
    "म": "m", "र": "r", "ृ": "r", "व": "v", "ह": "h",
}
_NUKTA = "\u093c"


def _words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text.casefold()).replace(_NUKTA, "")
    text = "".join(str(unicodedata.digit(ch)) if ch.isdigit() else ch for ch in text)
    return re.sub(r"[^\w\u0900-\u097f]+", " ", text).split()


def _stems(word: str) -> set[str]:
    """The word itself, and the word without an attached Devanagari ending."""
    stems = {word}
    if _DEVANAGARI.search(word):
        for ending in _ENDINGS:
            if word.endswith(ending) and len(word) - len(ending) >= 2:
                stem = word[: -len(ending)]
                stems.add(stem)
                if stem.endswith("ा"):
                    stems.add(stem[:-1])
    return stems


def _sound(word: str) -> str:
    """Consonant outline shared by both scripts. Digits are kept unchanged."""
    if _DEVANAGARI.search(word):
        # Village names: गाव and गांव are both written "gaon" in English.
        word = re.sub(r"गां?व$", "गान", word.replace("व्ह", "व"))
        raw = ""
        for index, ch in enumerate(word):
            sound = ch if ch.isdigit() else _SOUNDS.get(ch, "")
            joined = ch == "्" or word[index + 1:index + 2] == "्"
            raw += sound if joined else f"{sound} "
    else:
        word = re.sub(r"ga+v$", "gaon", word)
        text = re.sub(r"(?<=[aeo])w(?=[^aeiou]|$)", "", word)
        for old, new in (("tion", "sn"), ("sch", "sk"), ("ck", "k"), ("ch", "1c"), ("sh", "s"), ("ph", "p"), ("x", "ks")):
            text = text.replace(old, new)
        text = re.sub(r"(?<!1)c(?=[eiy])", "s", text)
        text = re.sub(r"(?<!1)c", "k", text).replace("1c", "c")
        text = re.sub(r"(?<=[kgcjtdbp])h", "", text)
        text = text.translate(str.maketrans({"f": "p", "w": "v", "z": "j", "q": "k"}))
        raw = re.sub(r"[aeiouy]", " ", text)
    raw = re.sub(r"m(?= *[pb])", "n", raw)
    return re.sub(r"([a-z])\1+", r"\1", raw).replace(" ", "")


def place_was_said(value: str, report: str | None) -> bool:
    wanted, said = _words(value), _words(report or "")
    if not wanted or not said:
        return False
    size = len(wanted)
    for start in range(len(said) - size + 1):
        if all(word in _stems(said[start + offset]) for offset, word in enumerate(wanted)):
            return True

    # Only compare sounds across scripts. Within one script a different spelling
    # can be a different place, for example Rampur and Rampuri.
    wants_devanagari = bool(_DEVANAGARI.search(value))
    outline = "".join(map(_sound, wanted))
    if len(re.sub(r"\d", "", outline)) < 3:
        return False
    for start in range(len(said)):
        partial = {""}
        for word in said[start:start + size + 2]:
            if not word.isdigit() and bool(_DEVANAGARI.search(word)) == wants_devanagari:
                break
            sounds = {_sound(stem) for stem in _stems(word)}
            partial = {left + right for left in partial for right in sounds if outline.startswith(left + right)}
            if outline in partial:
                return True
            if not partial:
                break
    return False
