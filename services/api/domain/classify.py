"""Deterministic Part 1 classifier + policy lookup.

Part 1 has NO LLM: this is a fixed keyword rule engine that maps scrubbed text
to a canonical category/department (``category_master`` C001–C030) and reads
policy flags (sensitive / identity_hiding / priority). Codes, labels, departments
and flags MATCH the seed ``grievance_category_master`` so the deterministic path
is consistent with the catalog and the admin/worker side.

Key behavior: ``classify`` returns ``None`` when no civic keyword matches, so the
caller asks the citizen to describe the issue instead of filing a mislabeled
grievance — this is the main guard against junk / false inputs. Sensitive and
safety categories are checked FIRST so they are never shadowed by a generic word.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from nivaran_contracts import Urgency

from nivaran_catalog.talukas import scan_taluka


@dataclass(frozen=True)
class CategoryPolicy:
    category_id: str
    category_label: str
    department_id: str
    default_priority: Urgency = Urgency.MEDIUM
    sensitive: bool = False
    identity_hiding: bool = False


def _p(cid, label, dept, pri=Urgency.MEDIUM, sensitive=False, hiding=False) -> CategoryPolicy:
    return CategoryPolicy(cid, label, dept, pri, sensitive, hiding)


C = Urgency  # alias for brevity below

# Ordered keyword -> canonical policy. First matching rule wins, so sensitive /
# safety categories are listed FIRST (a threat "near the water tank" is a safety
# issue, not a water issue). Keywords are matched as case-insensitive substrings.
_RULES: list[tuple[tuple[str, ...], CategoryPolicy]] = [
    # --- sensitive / safety (checked FIRST; mandatory human review, MASKED_RELAY) ---
    (("harass", "molest", "stalk", "dowry", "eve tease", "eve-teasing", "women safety",
      "woman safety", "domestic violence",
      "छेड", "छळ", "विनयभंग", "उत्पीडन", "उत्पीड़न", "अत्याचार"),
     _p("C017", "Women and Child Welfare / Women safety / harassment concern", "D017",
        C.CRITICAL, True, True)),
    (("child safety", "child abuse", "child labour", "child labor", "child protection",
      "minor", "kidnap", "बाल सुरक्षा", "बालमजुरी"),
     _p("C018", "Women and Child Welfare / Child safety / protection concern", "D018",
        C.CRITICAL, True, True)),
    (("threat", "threaten", "weapon", "gunpoint", "bomb", "riot", "assault",
      "attacked", "attack on", "danger to life", "धमकी", "हल्ला", "हमला", "मारहाण"),
     _p("C026", "Public Safety / Threat / immediate public safety concern", "D016",
        C.CRITICAL, True, True)),
    (("exposed wire", "live wire", "electric wire", "bare wire", "open wire",
      "wire hanging", "hanging wire", "electric shock", "electrical hazard", "electrocut",
      "current", "spark", "वीज", "करंट", "तार", "विजेचा धक्का", "बिजली का तार"),
     _p("C010", "Street Lighting and Electricity / Exposed wire / electrical hazard", "D005",
        C.CRITICAL, True, True)),
    (("confidential medical", "medical privacy", "hiv", "mental health"),
     _p("C030", "Public Health Services / Confidential medical-service access concern", "D004",
        C.HIGH, True, True)),
    # --- water supply ---
    # Tank overflow must win over generic flooding (C027) so paraphrases cluster.
    (("tank overflow", "tank overflowing", "tank valve", "tank burst", "tank leaking",
      "tank leakage", "overhead water tank overflow", "पानी की टंकी", "पाण्याच्या टाकी",
      "पाण्याची टाकी", "टंकी ओवरफ्लो", "टाकी ओव्हरफ्लो",
      "leak", "leaking", "leakage", "pipe burst", "burst pipe", "pipeline", "pipe",
      "गळती", "गळत", "पाईप", "रिसाव", "लीक"),
     _p("C003", "Water Supply / Pipeline leakage", "D002", C.HIGH)),
    (("dirty water", "water quality", "contaminat", "muddy water", "smelly water",
      "polluted water", "unsafe water", "गढूळ पाणी", "दूषित पाणी", "गंदा पानी"),
     _p("C005", "Water Supply / Water quality concern", "D002", C.HIGH)),
    (("no water", "water supply", "water shortage", "tanker", "water not coming",
      "tap water", "पाणीपुरवठा", "पाणी नाही", "पाणी येत नाही", "पानी नहीं", "नळाला पाणी",
      "नळ"),
     _p("C004", "Water Supply / Irregular water supply", "D002", C.MEDIUM)),
    # --- sanitation / drainage / flooding (dumping before collection) ---
    (("dump", "dumping", "litter", "garbage pile", "waste pile", "trash pile",
      "उकिरडा", "कचरा टाक", "घाण", "कचऱ्याचा ढीग"),
     _p("C007", "Sanitation and Waste / Open dumping / litter", "D003", C.MEDIUM)),
    (("garbage", "trash", "waste not", "not collected", "waste collection", "uncollected",
      "कचरा", "कचरा उचल", "कूड़ा"),
     _p("C006", "Sanitation and Waste / Missed waste collection", "D003", C.MEDIUM)),
    (("drain", "drainage", "sewage", "sewer", "gutter", "nala", "नाली", "गटार",
      "सांडपाणी", "नाला", "तुंबल"),
     _p("C008", "Drainage and Flooding / Blocked drainage", "D003", C.HIGH)),
    (("flood", "flooding", "waterlogg", "water logging", "storm", "inundat",
      "पूर", "बाढ़", "पाणी साच"),
     _p("C027", "Disaster Management / Localised flooding / storm damage", "D019", C.CRITICAL)),
    # --- roads / lighting ---
    (("pothole", "road", "रस्ता", "रस्त्या", "सड़क", "गड्ढा", "खड्डा", "खड्डे"),
     _p("C001", "Roads and Infrastructure / Potholes / damaged roads", "D001", C.HIGH)),
    (("footpath", "sidewalk", "pavement", "पदपथ"),
     _p("C002", "Roads and Infrastructure / Footpath / sidewalk damage", "D001", C.MEDIUM)),
    (("streetlight", "street light", "lamp post", "light not working", "no streetlight",
      "dark street", "lights not working", "पथदिवा", "दिवा", "पथदिवे", "लाईट", "बत्ती"),
     _p("C009", "Street Lighting and Electricity / Streetlight not working", "D005", C.MEDIUM)),
    # --- public health / civic services ---
    (("health centre", "health center", "phc", "dispensary", "clinic", "आरोग्य केंद्र"),
     _p("C011", "Public Health Services / Public health centre facility issue", "D004", C.MEDIUM)),
    (("public toilet", "open defec", "unsafe sanitation", "dirty toilet", "शौचालय"),
     _p("C012", "Public Health Services / Unsafe public sanitation condition", "D004", C.HIGH)),
    (("certificate", "domicile", "दाखला", "प्रमाणपत्र", "प्रमाणपत्रा"),
     _p("C013", "Revenue and Land Records / Delayed certificate / record service", "D006", C.LOW)),
    (("land record", "7/12", "satbara", "mutation", "फेरफार", "सातबारा", "जमीन रेकॉर्ड"),
     _p("C014", "Revenue and Land Records / Land record correction request", "D006", C.MEDIUM)),
    (("gram panchayat", "panchayat", "ग्रामपंचायत", "ग्राम पंचायत"),
     _p("C015", "Rural Civic Services / Gram panchayat service issue", "D007", C.MEDIUM)),
    (("playground", "public park", "garden", "public space", "open space", "उद्यान", "बाग"),
     _p("C016", "Municipal Civic Services / Public park / public space maintenance", "D008", C.LOW)),
    (("pension", "welfare scheme", "subsidy", "yojana", "scheme application", "योजना",
      "निवृत्तीवेतन", "अनुदान"),
     _p("C019", "Social Welfare / Welfare scheme application delay", "D010", C.MEDIUM)),
    (("school", "classroom", "शाळा", "विद्यालय", "स्कूल"),
     _p("C020", "Education / Government school infrastructure issue", "D011", C.MEDIUM)),
    (("bus stop", "bus stand", "public transport", "bus service", "बस", "एसटी"),
     _p("C021", "Transport / Bus stop / public transport facility issue", "D012", C.MEDIUM)),
    (("agriculture", "crop", "fertilizer", "farmer", "शेती", "खत", "पीक"),
     _p("C022", "Agriculture / Agricultural extension service request", "D013", C.MEDIUM)),
    (("irrigation", "canal", "सिंचन", "कालवा", "नहर"),
     _p("C023", "Agriculture / Irrigation support / canal maintenance", "D013", C.HIGH)),
    (("veterinary", "cattle", "livestock", "stray dog", "stray cattle", "पशु", "जनावर"),
     _p("C024", "Animal Husbandry / Veterinary service access issue", "D014", C.MEDIUM)),
    (("ration", "pds", "fair price shop", "kerosene", "रेशन", "धान्य", "राशन"),
     _p("C025", "Food and Civil Supplies / Ration shop service grievance", "D015", C.MEDIUM)),
    (("wrong department", "misrouted", "routed to wrong"),
     _p("C028", "District Coordination / Complaint routed to wrong department", "D020", C.LOW)),
    (("still not resolved", "again and again", "no action taken", "not resolved yet",
      "unresolved", "pending for months"),
     _p("C029", "District Coordination / Repeated unresolved civic issue", "D020", C.HIGH)),
]

#: Generic "District Coordination" buckets an LLM falls back to when it cannot
#: confidently categorize (e.g. gibberish / vague text). At INTAKE we treat these
#: as low-confidence and ask the citizen to describe the issue instead of filing
#: it — the main guard that also covers the LLM path (not just keyword matching).
LOW_CONFIDENCE_CATEGORIES: frozenset[str] = frozenset({"C028", "C029"})

#: Nanded district talukas — the CLOSED location set (matches reference + seed data).
KNOWN_TALUKAS: tuple[str, ...] = (
    "Ardhapur", "Bhokar", "Biloli", "Degloor", "Dharmabad", "Hadgaon",
    "Himayatnagar", "Kandhar", "Kinwat", "Loha", "Mahur", "Mudkhed",
    "Mukhed", "Naigaon", "Nanded", "Umri",
)


@dataclass(frozen=True)
class ClassifyResult:
    policy: CategoryPolicy


def policy_for(category_id: str | None) -> CategoryPolicy | None:
    if not category_id:
        return None
    for _keywords, policy in _RULES:
        if policy.category_id == category_id:
            return policy
    return None


def classify(scrubbed_text: str | None) -> CategoryPolicy | None:
    """Map scrubbed text to a canonical CategoryPolicy, or ``None`` when no civic
    keyword matches (caller then asks the citizen to describe the issue). Never
    guesses a sensitive category for unmatched text."""
    text = (scrubbed_text or "").lower()
    for keywords, policy in _RULES:
        if any(k in text for k in keywords):
            return policy
    return None


def extract_taluka(text: str | None) -> str | None:
    """Match the first known Nanded taluka named in the text.

    Robust to English (case-insensitive, word-boundary) AND common Devanagari
    spellings (hi/mr), so a taluka already present in the complaint is auto-filled
    and never redundantly re-asked. Returns the canonical English spelling.
    """
    return scan_taluka(text)


def match_taluka(text: str | None, talukas) -> str | None:
    """Match against an explicit CLOSED taluka list (the catalog's list).

    Used to unify the API and the intake agent on the exact same valid talukas.
    Resolves English/Devanagari names to canonical, then returns the catalog's
    own spelling only when the taluka is in ``talukas``.
    """
    return scan_taluka(text, allowed=talukas)


#: Locality/landmark suffixes — a place name usually ends in one of these.
_LOCALITY_SUFFIXES: tuple[str, ...] = (
    "nagar", "colony", "chowk", "chawl", "wadi", "vasti", "basti", "peth",
    "road", "marg", "gali", "galli",
)
# A proper-noun phrase (1-4 Capitalised words) whose LAST word is / ends in a
# place suffix — captures the whole "Shivaji Nagar" / "Stationroad", not the bare
# suffix. Anchored on an initial capital so ordinary prose words don't match.
_LOCALITY_SUFFIX_RE = re.compile(
    r"\b([A-Z][\w]*(?:\s+[A-Z][\w]*){0,3})\b",
)
# A short proper-noun phrase right after a locational preposition / landmark word.
_NEAR_RE = re.compile(
    r"(?:near|beside|opposite|behind)\s+(?:the\s+)?"
    r"([A-Z][\w]*(?:\s+[A-Z][\w]*){0,3})",
    re.IGNORECASE,
)


def _ends_in_suffix(phrase: str) -> bool:
    last = phrase.split()[-1].lower()
    return any(last == sfx or (len(last) > len(sfx) + 1 and last.endswith(sfx))
               for sfx in _LOCALITY_SUFFIXES)


def extract_locality(text: str | None) -> str | None:
    """Best-effort OPTIONAL locality/landmark capture (never gates confirm).

    Conservative: a Capitalised phrase ending in a place suffix (``Shivaji Nagar``,
    ``Station Road``), else a short proper-noun phrase after near/beside/opposite.
    Returns ``None`` when nothing clearly reads as a place, so it only ever adds
    signal. A taluka name is never returned here (that is the taluka slot's job).
    """
    if not text:
        return None
    for m in _LOCALITY_SUFFIX_RE.finditer(text):
        phrase = m.group(1).strip()
        if _ends_in_suffix(phrase) and scan_taluka(phrase) is None:
            return phrase[:80]
    m = _NEAR_RE.search(text)
    if m:
        phrase = m.group(1).strip()
        if phrase and scan_taluka(phrase) is None:
            return phrase[:80]
    return None


__all__ = ["CategoryPolicy", "ClassifyResult", "classify", "policy_for", "extract_taluka",
           "match_taluka", "extract_locality", "KNOWN_TALUKAS", "LOW_CONFIDENCE_CATEGORIES"]
