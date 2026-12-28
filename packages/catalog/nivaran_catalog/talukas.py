"""Stable T001–T016 ids for the 16 Nanded district talukas.

Also hosts the ONE taluka text-scanner shared by the intake API and the LangGraph
agent, so a taluka named anywhere in a complaint (English OR Devanagari for hi/mr)
is auto-filled into ``broad_location_taluka`` and never redundantly re-asked.
"""

from __future__ import annotations

import re

# Alphabetical assignment so seed and migrations stay deterministic.
TALUKA_NAMES: tuple[str, ...] = (
    "Ardhapur",
    "Bhokar",
    "Biloli",
    "Degloor",
    "Dharmabad",
    "Hadgaon",
    "Himayatnagar",
    "Kandhar",
    "Kinwat",
    "Loha",
    "Mahur",
    "Mudkhed",
    "Mukhed",
    "Naigaon",
    "Nanded",
    "Umri",
)

TALUKA_IDS: dict[str, str] = {
    name: f"T{index:03d}" for index, name in enumerate(TALUKA_NAMES, start=1)
}
TALUKA_NAMES_BY_ID: dict[str, str] = {tid: name for name, tid in TALUKA_IDS.items()}


def taluka_id_for_name(name: str | None) -> str | None:
    if not name:
        return None
    return TALUKA_IDS.get(name.strip())


def taluka_name_for_id(taluka_id: str | None) -> str | None:
    if not taluka_id:
        return None
    return TALUKA_NAMES_BY_ID.get(taluka_id.strip())


# --- taluka text scanner (shared by API + agent) --------------------------
#
# Devanagari spellings (hi/mr) → canonical English name. Citizens write the
# taluka in Marathi/Hindi far more often than English, so a name present in the
# complaint was being missed and re-asked. Several common spelling variants are
# listed per taluka (anusvara vs. half-letter forms, long/short vowels).
TALUKA_DEVANAGARI_ALIASES: dict[str, tuple[str, ...]] = {
    "Ardhapur": ("अर्धापूर", "अर्धापुर"),
    "Bhokar": ("भोकर",),
    "Biloli": ("बिलोली",),
    "Degloor": ("देगलूर", "देगलुर"),
    "Dharmabad": ("धर्माबाद",),
    "Hadgaon": ("हदगाव", "हादगाव", "हदगांव"),
    "Himayatnagar": ("हिमायतनगर",),
    "Kandhar": ("कंधार", "कंधारा"),
    "Kinwat": ("किनवट",),
    "Loha": ("लोहा",),
    "Mahur": ("माहूर", "माहुर"),
    "Mudkhed": ("मुदखेड", "मुदखेड़", "मुधखेड़"),
    "Mukhed": ("मुखेड",),
    "Naigaon": ("नायगाव", "नायगांव", "नायगाँव"),
    "Nanded": ("नांदेड", "नांदेड़", "नादेड"),
    "Umri": ("उमरी",),
}

#: Canonical English name → compiled word-boundary regex (case-insensitive).
#: Word boundaries avoid false positives (e.g. "Loha" inside "Lohara").
_LATIN_PATTERNS: dict[str, re.Pattern[str]] = {
    name: re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE) for name in TALUKA_NAMES
}


def _canonical_taluka_in(text: str | None) -> str | None:
    """Return the canonical English taluka named anywhere in ``text`` (English or
    Devanagari), or ``None``. First match in deterministic TALUKA_NAMES order."""
    if not text:
        return None
    for name in TALUKA_NAMES:
        if _LATIN_PATTERNS[name].search(text):
            return name
        for alias in TALUKA_DEVANAGARI_ALIASES.get(name, ()):  # substring: Devanagari
            if alias in text:                                   # has no reliable \b
                return name
    return None


def talukas_named(text: str | None) -> list[str]:
    """Every canonical taluka the citizen named, in order of last mention."""
    if not text:
        return []
    last: dict[str, int] = {}
    for name in TALUKA_NAMES:
        spots = [m.start() for m in _LATIN_PATTERNS[name].finditer(text)]
        spots += [text.rfind(a) for a in TALUKA_DEVANAGARI_ALIASES.get(name, ()) if a in text]
        if spots:
            last[name] = max(spots)
    return sorted(last, key=last.__getitem__)


def grounded_taluka(proposed: str | None, citizen_text: str | None) -> str | None:
    """Reject a taluka the citizen never said when they did name another one.

    "Nanded" is also the district, so any other named taluka wins over it. With
    no taluka in the text (GPS, village lookup) the proposal stands.
    """
    named = talukas_named(citizen_text)
    if not named or proposed in named:
        return proposed
    specific = [name for name in named if name != "Nanded"]
    return (specific or named)[-1]


def scan_taluka(text: str | None, allowed=None) -> str | None:
    """Find a known Nanded taluka named in ``text`` (English or Devanagari) and
    return the catalog's canonical spelling, or ``None``.

    ``allowed`` optionally constrains the result to a CLOSED catalog list (the
    live talukas table): the Devanagari/English name is resolved to canonical
    first, then returned only if that taluka is in ``allowed`` (case-insensitive),
    using ``allowed``'s own spelling. This keeps the API and the agent on one list.
    """
    canonical = _canonical_taluka_in(text)
    if canonical is None:
        return None
    if allowed is None:
        return canonical
    for t in allowed:
        if t and t.strip().lower() == canonical.lower():
            return t
    return None
