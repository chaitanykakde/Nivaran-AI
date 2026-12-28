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

from nivaran_catalog.talukas import TALUKA_DEVANAGARI_ALIASES, TALUKA_NAMES, scan_taluka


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
      "attacked", "attack on", "danger to life", "public safety", "safety hazard",
      "धमकी", "हल्ला", "हमला", "मारहाण", "खतरा", "सुरक्षा खतरा"),
     _p("C026", "Public Safety / Threat / immediate public safety concern", "D016",
        C.CRITICAL, True, True)),
    (("exposed wire", "live wire", "electric wire", "bare wire", "open wire",
      "wire hanging", "hanging wire", "electric shock", "electrical hazard", "electrocut",
      "current", "spark", "वीज", "करंट", "तार", "विजेचा धक्का", "बिजली का तार"),
     _p("C010", "Street Lighting and Electricity / Exposed wire / electrical hazard", "D005",
        C.CRITICAL, True, True)),
    (("confidential medical", "medical privacy", "hiv positive", "hiv status", "mental health",
      "गोपनीय वैद्यकीय", "गोपनीय चिकित्सा", "वैद्यकीय सेवा"),
     _p("C030", "Public Health Services / Confidential medical-service access concern", "D004",
        C.HIGH, True, True)),
    # --- water supply ---
    # Tank overflow must win over generic flooding (C027) so paraphrases cluster.
    (("tank overflow", "tank overflowing", "tank valve", "tank burst", "tank leaking",
      "tank leakage", "overhead water tank overflow", "पानी की टंकी", "पाण्याच्या टाकी",
      "पाण्याची टाकी", "टंकी ओवरफ्लो", "टाकी ओव्हरफ्लो",
      "leak", "leaking", "leakage", "pipe burst", "burst pipe", "water line has burst",
      "main burst", "water main", "pipeline", "pipe",
      "गळती", "गळत", "पाईप", "पाइप", "फट गई", "फुटली", "रिसाव", "लीक"),
     _p("C003", "Water Supply / Pipeline leakage", "D002", C.HIGH)),
    (("dirty water", "water quality", "contaminat", "muddy water", "smelly water",
      "polluted water", "unsafe water", "गढूळ पाणी", "दूषित पाणी", "गंदा पानी"),
     _p("C005", "Water Supply / Water quality concern", "D002", C.HIGH)),
    (("no water", "water supply", "water shortage", "tanker", "water not coming",
      "water is not coming", "tap water", "पाणीपुरवठा", "पाणी नाही",
      "पाणी येत नाही", "पानी नहीं", "पानी नहीं आ", "नळाला पाणी", "नळ"),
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
    (("pothole", "road damage", "damaged road", "road broken", "broken road",
      "road collapsed", "collapsed road", "road cave",
      "road", "रस्ता", "रस्त्या", "सड़क", "गड्ढा", "खड्डा", "खड्डे"),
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
    (("agriculture", "crop", "fertilizer", "farmer", "शेती", "रासायनिक खत", "पीक"),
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


#: Location-only tokens that must not, by themselves, count as a second hazard.
_WEAK_HAZARD_TOKENS: frozenset[str] = frozenset({
    "road", "रस्ता", "रस्त्या", "सड़क", "बस", "bus stand", "bus stop", "बस स्टैंड",
    "बस स्थानक", "दिवा", "लाईट", "बत्ती",
    "नळ", "pipe", "current", "तार", "वीज", "school", "शाळा", "विद्यालय", "स्कूल",
})


def _keyword_hit(text: str, keyword: str) -> bool:
    if keyword.isascii() and keyword.replace(" ", "").isalpha() and len(keyword) <= 4:
        return re.search(rf"\b{re.escape(keyword)}\b", text) is not None
    return keyword in text


def classify(scrubbed_text: str | None) -> CategoryPolicy | None:
    """Map scrubbed text to a canonical CategoryPolicy, or ``None`` when no civic
    keyword matches (caller then asks the citizen to describe the issue). Never
    guesses a sensitive category for unmatched text."""
    text = (scrubbed_text or "").lower()
    for keywords, policy in _RULES:
        if any(_keyword_hit(text, k) for k in keywords):
            return policy
    return None


def classify_all(scrubbed_text: str | None) -> list[CategoryPolicy]:
    """Return every distinct category with a strong hazard keyword, sensitive-first."""
    text = (scrubbed_text or "").lower()
    found: list[CategoryPolicy] = []
    seen: set[str] = set()
    primary = classify(scrubbed_text)
    if primary is not None:
        found.append(primary)
        seen.add(primary.category_id)
    for keywords, policy in _RULES:
        if policy.category_id in seen:
            continue
        strong = [k for k in keywords if k not in _WEAK_HAZARD_TOKENS]
        if any(_keyword_hit(text, k) for k in strong):
            found.append(policy)
            seen.add(policy.category_id)
    if (
        "C001" not in seen
        and any(tok in text for tok in ("road", "रस्ता", "सड़क"))
        and any(tok in text for tok in (
            "damage", "damaged", "broken", "crack", "pothole", "collapsed", "collapse",
            "खड्डा", "खड्डे", "गड्ढा", "क्षति",
        ))
    ):
        road = policy_for("C001")
        if road is not None:
            found.append(road)
    return found


#: Consequence categories that often co-occur with a primary water leak and are
#: not independent department hazards unless named as their own fault.
_CONSEQUENCE_OF_WATER = frozenset({"C004", "C027"})
_ROAD_DAMAGE = (
    "pothole", "road damage", "damaged road", "road broken", "broken road",
    "road collapsed", "collapsed", "collapse", "cave-in", "caved",
    "खड्डा", "खड्डे", "गड्ढा", "क्षति", "खचल", "तुटलेल", "टूटी सड़क", "सड़क टूट",
    "रस्ता खराब", "रस्ता तुट", "रस्ता खच",
)


def road_damage_mentioned(text: str | None) -> bool:
    raw = (text or "").lower()
    return any(tok in raw for tok in _ROAD_DAMAGE)


def secondary_supported(category_id: str, text: str | None, primary_id: str | None = None) -> bool:
    """Keep a secondary hazard only when the complaint independently names it."""
    if not category_id or category_id == primary_id:
        return False
    raw = text or ""
    if primary_id in {"C003", "C004"} and category_id in _CONSEQUENCE_OF_WATER:
        return False
    if category_id == "C001":
        return road_damage_mentioned(raw)
    policy = policy_for(category_id)
    if policy is None:
        return False
    hits = classify_all(raw)
    return any(hit.category_id == category_id for hit in hits)


def compound_from_hits(hits: list[CategoryPolicy]) -> tuple[bool, list[str], bool]:
    """Compound when 2+ distinct departments are clearly impacted."""
    if not hits:
        return False, [], False
    primary = hits[0]
    filtered = [primary]
    for hit in hits[1:]:
        if primary.category_id in {"C003", "C004"} and hit.category_id in _CONSEQUENCE_OF_WATER:
            continue
        filtered.append(hit)
    departments = {h.department_id for h in filtered}
    secondary = [h.category_id for h in filtered[1:]]
    is_compound = len(departments) >= 2 and len(filtered) >= 2
    return is_compound, secondary, is_compound


def owning_department(category_ids: list[str], department_of) -> tuple[str, bool]:
    """(department, needs_coordination) for one case. D020 only when departments differ."""
    departments = list(dict.fromkeys(d for d in (department_of(c) for c in category_ids) if d))
    if len(departments) == 1:
        return departments[0], False
    return "D020", len(departments) > 1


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
    r"\b(?:near|beside|opposite|behind)\s+(?:the\s+)?"
    r"([A-Z][\w]*(?:\s+[A-Z][\w]*){0,3})",
    re.IGNORECASE,
)


def _ends_in_suffix(phrase: str) -> bool:
    last = phrase.split()[-1].lower()
    return any(last == sfx or (len(last) > len(sfx) + 1 and last.endswith(sfx))
               for sfx in _LOCALITY_SUFFIXES)


def extract_locality(text: str | None) -> str | None:
    """Best-effort locality/landmark capture. Clause-bounded, never a taluka."""
    if not text:
        return None
    for m in _LOCALITY_SUFFIX_RE.finditer(text):
        phrase = m.group(1).strip()
        if _ends_in_suffix(phrase) and scan_taluka(phrase) is None:
            return phrase[:80]
    m = _NEAR_RE.search(text)
    if m:
        phrase = _bound_clause(m.group(1).strip())
        if phrase and scan_taluka(phrase) is None:
            return phrase[:80]
    return None


_UI_LOCATION_RE = re.compile(
    r"^(?P<place>.+?),\s*.+?\s+taluka,\s*.+?\s+district\s*$",
    re.IGNORECASE,
)
_NEAR_PLACE_RE = re.compile(
    r"\b(?:near|beside|opposite|behind|next to|at|pe|par)\s+(?:the\s+)?(.{3,80})",
    re.IGNORECASE,
)
_DEVANAGARI_NEAR_RE = re.compile(
    r"(.{2,40}?)\s*(?:के पास|च्या जवळ|जवळ|नाका)",
)
_DEVANAGARI_PLACE_RE = re.compile(
    r"([\u0900-\u097f]{2,}(?:\s+[\u0900-\u097f]{2,}){0,3}\s*"
    r"(?:चौक|चौका|रोड|बाजार|बस स्टँड|बस स्टैंड|बस स्थानक|शाळा|मंदिर|रुग्णालय))",
)
_HINGLISH_AFTER_RE = re.compile(
    r"((?:[A-Za-z][\w]*\s+){0,3}(?:chowk|naka|road|stand|market|nagar|colony))\s+\b(?:pe|par)\b",
    re.IGNORECASE,
)
_CLAUSE_CUT_RE = re.compile(
    r"[,.;]|\b(?:since|for|and|because|call me|my id|drinking water|say|in)\b",
    re.IGNORECASE,
)
_PLACE_CUE_RE = re.compile(
    r"(near|beside|opposite|behind|next to|road|street|lane|nagar|colony|chowk|"
    r"stand|apartment|building|block|ward|gali|market|hospital|school|temple|"
    r"bus|station|पास|जवळ|रस्ता|नगर|चौक|गल्ली|बस|स्थानक|इमारत|ब्लॉक|वॉर्ड|"
    r"बाजार|शाळा|मंदिर)",
    re.IGNORECASE,
)
_VAGUE_PLACE_RE = re.compile(
    r"(not sure|don't know|do not know|no idea|urgent|please help|still happening|"
    r"our street|our lane|our area|this area|पता नहीं|माहित नाही)",
    re.IGNORECASE,
)
_COMPLAINTISH_RE = re.compile(
    r"\b(leak|leaking|garbage|pothole|water|drain|streetlight|broken|not working|"
    r"problem|complaint|supply|stopped)\b",
    re.IGNORECASE,
)


def _bound_clause(phrase: str) -> str:
    text = _CLAUSE_CUT_RE.split(phrase, maxsplit=1)[0]
    text = re.split(r"\s+for\s+\d|\s+for\s+(?:two|three|several)", text, maxsplit=1, flags=re.IGNORECASE)[0]
    return re.sub(r"\s+", " ", text).strip(" ,.-")


def _strip_taluka_names(text: str, taluka: str | None) -> str:
    names = list(TALUKA_NAMES)
    if taluka:
        names.append(taluka)
    for name in names:
        text = re.sub(rf"\b{re.escape(name)}\b", " ", text, flags=re.IGNORECASE)
        for alias in TALUKA_DEVANAGARI_ALIASES.get(name, ()):
            text = text.replace(alias, " ")
    return text


def _clean_place_phrase(phrase: str, taluka: str | None) -> str | None:
    text = _bound_clause(phrase)
    text = _strip_taluka_names(text, taluka)
    text = re.sub(r"\b(taluka|district)\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" ,.-")
    if not text or len(text) < 3:
        return None
    if scan_taluka(text) is not None:
        return None
    if _VAGUE_PLACE_RE.search(text):
        return None
    if _COMPLAINTISH_RE.search(text) and not _PLACE_CUE_RE.search(text):
        return None
    return text[:80]


def normalize_landmark_proximity(text: str) -> str:
    """Separate the Marathi proximity suffix from an inflected landmark."""
    return re.sub(r"(चौक)ा?(?=जवळ|च्या जवळ)", r"\1 ", text)


def extract_exact_place(text: str | None, taluka: str | None = None, *, landmark_reply: bool = False) -> str | None:
    """Capture the incident landmark/road/block. Required before confirm.

    Prefers a structured UI reply, then a clause-bounded landmark in EN/HI/MR.
    Complaint tails after a comma or time clause are discarded.
    """
    if not text:
        return None
    raw = re.sub(r"^[A-Z]{3,}\d+\s+", "", normalize_landmark_proximity(text.strip()))
    latest = raw.split("\n")[-1].strip()
    for candidate in (latest, raw):
        ui = _UI_LOCATION_RE.match(candidate)
        if ui:
            ui_place = ui.group("place")
            nested_near = None
            for match in _NEAR_PLACE_RE.finditer(ui_place):
                nested_near = match
            if nested_near:
                place = _clean_place_phrase(nested_near.group(1), taluka)
                if place:
                    return place
            place = _clean_place_phrase(ui_place, taluka)
            if place and len(place.split()) <= 8:
                return place
        dev_near = _DEVANAGARI_NEAR_RE.search(candidate)
        if dev_near:
            place = _clean_place_phrase(dev_near.group(1), taluka)
            if place:
                return place
        dev_place = _DEVANAGARI_PLACE_RE.search(candidate)
        if dev_place:
            place = _clean_place_phrase(dev_place.group(1), taluka)
            if place:
                return place
        near = _NEAR_PLACE_RE.search(candidate)
        if near:
            place = _clean_place_phrase(near.group(1), taluka)
            if place:
                return place
        hinglish = _HINGLISH_AFTER_RE.search(candidate)
        if hinglish:
            place = _clean_place_phrase(hinglish.group(1), taluka)
            if place:
                return place
        found = extract_locality(candidate)
        if found:
            cleaned = _clean_place_phrase(found, taluka)
            if cleaned:
                return cleaned
        # Prefer a later landmark cue over a leading apology / correction clause.
        later_near = None
        for match in _NEAR_PLACE_RE.finditer(candidate):
            later_near = match
        if later_near:
            place = _clean_place_phrase(later_near.group(1), taluka)
            if place:
                return place
        if _VAGUE_PLACE_RE.search(candidate):
            continue
        if scan_taluka(candidate) and len(candidate.split()) <= 2:
            continue
        words = candidate.split()
        if (
            taluka
            and 1 <= len(words) <= 8
            and _PLACE_CUE_RE.search(candidate)
            and not _COMPLAINTISH_RE.search(candidate)
        ):
            place = _clean_place_phrase(candidate, taluka)
            if place:
                return place
    if landmark_reply:
        # A direct answer to a location prompt can be a landmark without a taluka.
        # Strip jurisdiction names before bounding clauses such as "Nanded, Kamgar Chowk".
        candidate = _strip_taluka_names(latest, taluka).strip(" ,.-")
        words = candidate.split()
        if (2 <= len(words) <= 8 and re.fullmatch(r"[\w\s,.'’-]+", candidate)
            and _PLACE_CUE_RE.search(candidate) and not _COMPLAINTISH_RE.search(candidate)):
            return _clean_place_phrase(candidate, taluka)
    return None


__all__ = ["CategoryPolicy", "ClassifyResult", "classify", "classify_all", "compound_from_hits",
           "policy_for", "extract_taluka", "match_taluka", "extract_locality", "extract_exact_place",
           "KNOWN_TALUKAS", "LOW_CONFIDENCE_CATEGORIES", "road_damage_mentioned", "secondary_supported"]
