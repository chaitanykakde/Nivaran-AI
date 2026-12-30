"""Pure 3-factor #INC matching. No DB, no LLM."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from nivaran_catalog.talukas import TALUKA_DEVANAGARI_ALIASES

ACTIVE_INCIDENT_STATUSES: frozenset[str] = frozenset(
    {"OPEN", "IN_REVIEW", "PARTIALLY_RESOLVED", "REOPENED"}
)
REVIEW_INCIDENT_STATUSES = {"WAITING_ON_DEPT", "READY_FOR_CENTRAL_APPROVAL"}
NEAR_MISS_FLOOR = 0.78
ATTACH_THRESHOLD = 0.81


@dataclass(frozen=True)
class IncidentCandidate:
    incident_id: str
    incident_code: str
    taluka_id: str
    category_id: str
    status: str
    centroid: list[float]
    created_at: datetime
    resolved_at: datetime | None = None
    is_private_isolated: bool = False
    locality: str | None = None
    complaint_text: str | None = None
    pin: tuple[float, float] | None = None


@dataclass(frozen=True)
class ClusterDecision:
    action: str  # ATTACH_ACTIVE | CREATE_NEW | POST_CLOSURE_SPIKE | NEAR_CLOSE_OVERLAP | UNMAPPED
    incident_id: str | None
    incident_code: str | None
    link_type: str | None
    score: float
    reason_code: str
    best_active_cosine: float = 0.0
    threshold_used: float = ATTACH_THRESHOLD
    candidate_incident_id: str | None = None


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = na = nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def make_incident_code(seq: int, *, year: int | None = None) -> str:
    year = year or datetime.now(timezone.utc).year
    return f"INC-{year:04d}-{seq:06d}"


def _within_window(a: datetime, b: datetime, window_hours: int) -> bool:
    return abs((a - b).total_seconds()) <= window_hours * 3600.0


_PLACE_STOPWORDS: frozenset[str] = frozenset(
    {
        "nanded", "ardhapur", "bhokar", "biloli", "degloor", "deglur", "dharmabad",
        "hadgaon", "himayatnagar", "kandhar", "kinwat", "loha", "mahoor", "mahur",
        "mudkhed", "mukhed", "naigaon", "umri",
        "taluka", "tq", "district", "dist", "maharashtra", "india",
        "near", "beside", "next", "opposite", "opp", "behind", "front", "side", "by",
        "at", "in", "on", "of", "the", "to", "and", "for", "from", "a", "an",
        "city", "town", "village", "area", "locality", "place", "main",
        "chowk", "nagar", "road", "rd", "lane", "street", "st", "marg", "galli", "ward",
        "no", "number", "since", "morning", "evening", "night", "yesterday", "today",
        "water", "drinking", "pipeline", "pipe", "leak", "leaking", "leakage", "burst",
        "flooding", "supply", "is", "are", "was", "has", "been",
    }
)


# Devanagari words that do not identify a place (hi/mr).
_PLACE_STOPWORDS_DEVANAGARI: frozenset[str] = frozenset(
    "के का की को में मे पर से और है हैं हो पास नजदीक निकट सामने पीछे बगल मेन मुख्य रोड रस्ता रस्त्यावर रास्ता सड़क सडक "
    "गली चौक नगर वार्ड प्रभाग क्रमांक नंबर तालुका तहसील जिला जिल्हा शहर गांव गाँव गाव परिसर भाग आणि येथे येथील जवळ "
    "समोर मागे शेजारी वर पाणी पानी पाइप पाइपलाइन पाईपलाईन लीक गळती".split()
) | frozenset(a for aliases in TALUKA_DEVANAGARI_ALIASES.values() for a in aliases)

# Landmark nouns that are translated, not transliterated, between languages.
_LANDMARK_WORDS: dict[str, str] = {
    "शाळा": "school", "शाळेजवळ": "school", "शाळेसमोर": "school", "विद्यालय": "school", "स्कूल": "school",
    "मंदिर": "temple", "मंदिराजवळ": "temple", "mandir": "temple",
    "मस्जिद": "mosque", "मशीद": "mosque", "masjid": "mosque",
    "अस्पताल": "hospital", "रुग्णालय": "hospital", "दवाखाना": "hospital", "हॉस्पिटल": "hospital",
    "बाजार": "market", "bazaar": "market", "bazar": "market", "मार्केट": "market",
    "बसस्थानक": "stand", "स्थानक": "stand", "स्टेशन": "station", "रेलवे": "railway", "रेल्वे": "railway",
    "पुतळा": "statue", "putala": "statue", "पुतला": "statue", "टाकी": "tank", "टंकी": "tank",
}

_DEVANAGARI_CONSONANTS: dict[str, str] = {
    "क": "k", "ख": "k", "ग": "g", "घ": "g", "ङ": "n", "च": "c", "छ": "c", "ज": "j", "झ": "j", "ञ": "n",
    "ट": "t", "ठ": "t", "ड": "d", "ढ": "d", "ण": "n", "त": "t", "थ": "t", "द": "d", "ध": "d", "न": "n",
    "प": "p", "फ": "f", "ब": "b", "भ": "b", "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "s", "ष": "s", "स": "s", "ह": "h", "ं": "n", "ँ": "n",
}


def _is_devanagari(token: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in token)


def _sound_key(token: str) -> str:
    """Consonant skeleton shared by a word's English and Devanagari spellings."""
    if token in _LANDMARK_WORDS:
        token = _LANDMARK_WORDS[token]
    if _is_devanagari(token):
        raw = "".join(_DEVANAGARI_CONSONANTS.get(ch, "") for ch in token)
    else:
        raw = token
        for src, dst in (("ph", "f"), ("sh", "s"), ("ch", "c"), ("kh", "k"), ("gh", "g"), ("th", "t"),
                         ("dh", "d"), ("bh", "b"), ("jh", "j"), ("w", "v"), ("z", "j"), ("q", "k")):
            raw = raw.replace(src, dst)
        raw = re.sub(r"[aeiou]", "", raw)
    return re.sub(r"(.)\1+", r"\1", raw)


def _share_place(left: set[str], right: set[str]) -> bool:
    """Shared token, or the same name written in the other script."""
    if left & right:
        return True
    for a in left:
        for b in right:
            if not (_is_devanagari(a) or _is_devanagari(b)):
                continue
            key = _sound_key(a)
            if len(key) >= 3 and key == _sound_key(b):
                return True
    return False


def _normalize_place(value: str | None) -> str:
    text = (value or "").lower()
    text = re.sub(r"\bbus\s*[-]?\s*stand\b|\bbustand\b", " bus stand ", text)
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", text).strip()


def specific_place_tokens(value: str | None) -> set[str]:
    """Return place-identifying tokens after stripping generic/taluka stop words."""
    tokens = _normalize_place(value).split()
    return {
        t for t in tokens
        if len(t) > 1 and t not in _PLACE_STOPWORDS and t not in _PLACE_STOPWORDS_DEVANAGARI
    }


_NUMBERED_PLACE = re.compile(
    r"(?<!\w)(ward|प्रभाग|वार्ड|sector|सेक्टर|plot|प्लॉट)\s*(?:no\.?|number|क्रमांक|नंबर)?\s*([0-9०-९]+)(?!\w)",
    re.IGNORECASE,
)
_PLACE_KIND = {
    "ward": "ward", "प्रभाग": "ward", "वार्ड": "ward",
    "sector": "sector", "सेक्टर": "sector", "plot": "plot", "प्लॉट": "plot",
}


def _numbered_places(value: str | None) -> dict[str, set[int]]:
    places: dict[str, set[int]] = {}
    for kind, number in _NUMBERED_PLACE.findall((value or "").lower()):
        places.setdefault(_PLACE_KIND[kind], set()).add(int(number))
    return places


def grouping_location(landmark: str | None, locality: str | None, address: str | None) -> str | None:
    place = next((value.strip() for value in (landmark, locality, address) if value and value.strip()), None)
    if not place or not address or place == address.strip():
        return place
    qualifiers = _numbered_places(address)
    return " ".join([place, *(f"{kind} {number}" for kind, numbers in qualifiers.items() for number in sorted(numbers))])


def places_conflict(left: str | None, right: str | None) -> bool:
    """Check precise address qualifiers before matching landmark names."""
    left_numbers, right_numbers = _numbered_places(left), _numbered_places(right)
    if any(left_numbers[kind].isdisjoint(right_numbers[kind]) for kind in left_numbers.keys() & right_numbers):
        return True
    a = specific_place_tokens(left)
    b = specific_place_tokens(right)
    if not a or not b:
        return False
    return not _share_place(a, b)


def locality_overlap(left: str | None, right: str | None) -> bool:
    a, b = _normalize_place(left), _normalize_place(right)
    if not a or not b:
        return False
    sa, sb = specific_place_tokens(left), specific_place_tokens(right)
    if sa and sb:
        return _share_place(sa, sb)
    return a == b or a in b or b in a


def same_incident_location(left, right, left_pin=None, right_pin=None):
    """Require precise evidence before joining work that is already underway."""
    if places_conflict(left, right):
        return False
    if left_pin and right_pin:
        latitude, longitude = left_pin
        other_latitude, other_longitude = right_pin
        metres = 111_320 * math.hypot(
            latitude - other_latitude,
            (longitude - other_longitude) * math.cos(math.radians((latitude + other_latitude) / 2)),
        )
        return metres <= 35
    return bool(
        len(specific_place_tokens(left)) >= 2
        and _normalize_place(left) == _normalize_place(right)
    )


def lexical_overlap(left: str | None, right: str | None) -> bool:
    a = set(_normalize_place(left).split())
    b = set(_normalize_place(right).split())
    if not a or not b:
        return False
    return len(a & b) / max(len(a | b), 1) >= 0.35


def decide_cluster(
    *,
    taluka_id: str | None,
    category_id: str,
    vector: list[float],
    occurred_at: datetime,
    active: list[IncidentCandidate],
    recently_resolved: list[IncidentCandidate],
    sensitive: bool,
    identity_hiding: bool,
    similarity_threshold: float = ATTACH_THRESHOLD,
    window_hours: int = 72,
    grace_hours: int = 48,
    locality: str | None = None,
    complaint_text: str | None = None,
    pin: tuple[float, float] | None = None,
    allow_late_attach: bool = True,
) -> ClusterDecision:
    """Deterministic match. Sensitive cases never join a public incident."""
    if sensitive or identity_hiding:
        return ClusterDecision(
            action="CREATE_NEW",
            incident_id=None,
            incident_code=None,
            link_type=None,
            score=0.0,
            reason_code="PRIVATE_ISOLATED",
            threshold_used=similarity_threshold,
        )

    if not taluka_id or taluka_id == "UNMAPPED":
        return ClusterDecision(
            action="CREATE_NEW",
            incident_id=None,
            incident_code=None,
            link_type=None,
            score=0.0,
            reason_code="UNMAPPED_LOCATION",
            threshold_used=similarity_threshold,
        )

    best: IncidentCandidate | None = None
    best_score = 0.0
    best_compatible: IncidentCandidate | None = None
    best_compatible_score = 0.0
    near: IncidentCandidate | None = None
    near_score = 0.0
    eligible_active: IncidentCandidate | None = None
    eligible_score = 0.0
    late_attach = False
    for cand in active:
        if cand.is_private_isolated:
            continue
        if cand.taluka_id != taluka_id or cand.category_id != category_id:
            continue
        if cand.status not in ACTIVE_INCIDENT_STATUSES | REVIEW_INCIDENT_STATUSES:
            continue
        if not _within_window(occurred_at, cand.created_at, window_hours):
            continue
        score = cosine_similarity(vector, cand.centroid)
        if score > best_score:
            best = cand
            best_score = score
        if places_conflict(locality, cand.locality):
            # Two complaints naming distinct landmarks/localities in the same taluka
            # stay separate incidents (best_score is still tracked for CANDIDATE_RELATED).
            continue
        if score > best_compatible_score:
            best_compatible, best_compatible_score = cand, score
        if cand.status in REVIEW_INCIDENT_STATUSES:
            if (allow_late_attach and score >= similarity_threshold and score > eligible_score
                and same_incident_location(locality, cand.locality, pin, cand.pin)):
                eligible_active, eligible_score, late_attach = cand, score, True
            continue
        effective_threshold = similarity_threshold
        incoming_place = specific_place_tokens(locality)
        if incoming_place and not specific_place_tokens(cand.locality) and cand.complaint_text:
            cand_text_tokens = set(_normalize_place(cand.complaint_text).split())
            if not _share_place(incoming_place, cand_text_tokens):
                # Candidate has no matching landmark in either locality or complaint text;
                # require stronger semantic confidence to avoid merging unrelated spots/faults.
                effective_threshold = max(similarity_threshold, 0.87)
        if score >= effective_threshold and score > eligible_score:
            eligible_active = cand
            eligible_score = score
            late_attach = False
        overlap = locality_overlap(locality, cand.locality) or lexical_overlap(
            complaint_text, cand.complaint_text
        )
        if NEAR_MISS_FLOOR <= score < effective_threshold and overlap and score > near_score:
            near = cand
            near_score = score

    if eligible_active is not None:
        return ClusterDecision(
            action="ATTACH_ACTIVE",
            incident_id=eligible_active.incident_id,
            incident_code=eligible_active.incident_code,
            link_type=None,
            score=eligible_score,
            reason_code="ATTACHED_ACTIVE_WORK" if late_attach else "ATTACHED_ACTIVE",
            best_active_cosine=best_score,
            threshold_used=similarity_threshold,
            candidate_incident_id=eligible_active.incident_id,
        )
    if near is not None:
        return ClusterDecision(
            action="ATTACH_ACTIVE",
            incident_id=near.incident_id,
            incident_code=near.incident_code,
            link_type="CANDIDATE_RELATED",
            score=near_score,
            reason_code="ATTACHED_NEAR_MISS",
            best_active_cosine=best_score,
            threshold_used=NEAR_MISS_FLOOR,
            candidate_incident_id=near.incident_id,
        )
    # Hard rule: an eligible OPEN incident at cosine >= 0.78 blocks POST_CLOSURE_SPIKE.
    if best_compatible is not None and best_compatible_score >= NEAR_MISS_FLOOR:
        return ClusterDecision(
            action="CREATE_NEW",
            incident_id=None,
            incident_code=None,
            link_type="CANDIDATE_RELATED",
            score=best_compatible_score,
            reason_code="CANDIDATE_RELATED",
            best_active_cosine=best_score,
            threshold_used=NEAR_MISS_FLOOR,
            candidate_incident_id=best_compatible.incident_id,
        )

    grace_best: IncidentCandidate | None = None
    grace_score = 0.0
    for cand in recently_resolved:
        if cand.is_private_isolated or places_conflict(locality, cand.locality):
            continue
        if cand.taluka_id != taluka_id or cand.category_id != category_id:
            continue
        if cand.resolved_at is None:
            continue
        if not _within_window(occurred_at, cand.resolved_at, grace_hours):
            continue
        score = cosine_similarity(vector, cand.centroid)
        if score >= similarity_threshold and score > grace_score:
            grace_best = cand
            grace_score = score
    if grace_best is not None:
        return ClusterDecision(
            action="POST_CLOSURE_SPIKE",
            incident_id=grace_best.incident_id,
            incident_code=grace_best.incident_code,
            link_type="POST_CLOSURE_SPIKE",
            score=grace_score,
            reason_code="POST_CLOSURE_SPIKE",
            best_active_cosine=best_score,
            threshold_used=similarity_threshold,
            candidate_incident_id=grace_best.incident_id,
        )

    if best is not None and best_score >= NEAR_MISS_FLOOR:
        return ClusterDecision(
            action="CREATE_NEW", incident_id=None, incident_code=None, link_type="CANDIDATE_RELATED",
            score=best_score, reason_code="CANDIDATE_RELATED", best_active_cosine=best_score,
            threshold_used=NEAR_MISS_FLOOR, candidate_incident_id=best.incident_id,
        )

    return ClusterDecision(
        action="CREATE_NEW",
        incident_id=None,
        incident_code=None,
        link_type=None,
        score=0.0,
        reason_code="CREATED_NEW",
        best_active_cosine=best_score,
        threshold_used=similarity_threshold,
        candidate_incident_id=best.incident_id if best is not None else None,
    )


def update_centroid(old: list[float], new: list[float], member_count: int) -> list[float]:
    if not old:
        return list(new)
    n = max(member_count, 1)
    mixed = [(o * n + v) / (n + 1) for o, v in zip(old, new)]
    norm = math.sqrt(sum(x * x for x in mixed)) or 1.0
    return [x / norm for x in mixed]
