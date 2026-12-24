"""Public reference data for client dropdowns (talukas, categories).

Read-only, no auth, no PII — safe to cache on the client. Powers the interactive
UI (e.g. the taluka dropdown shown when ``broad_location_taluka`` is missing) and
the category list. Values are the canonical closed sets from the Part 1 schema
(Nanded district talukas; category master C001–C030), hardcoded so the endpoint
has no file/DB dependency inside the container.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api/reference", tags=["reference"])

#: Nanded district talukas (closed set used by the taluka resolver).
TALUKAS: list[str] = [
    "Ardhapur", "Bhokar", "Biloli", "Degloor", "Dharmabad", "Hadgaon",
    "Himayatnagar", "Kandhar", "Kinwat", "Loha", "Mahur", "Mudkhed",
    "Mukhed", "Naigaon", "Nanded", "Umri",
]

#: Category master (id, human label, sensitivity flag). Sensitive categories force
#: MASKED_RELAY privacy server-side regardless of what the client sends.
_SENSITIVE = {"C010", "C017", "C018", "C026", "C030"}
_CATEGORY_LABELS: list[tuple[str, str]] = [
    ("C001", "Roads and Infrastructure — Potholes / damaged roads"),
    ("C002", "Roads and Infrastructure — Footpath / sidewalk damage"),
    ("C003", "Water Supply — Pipeline leakage"),
    ("C004", "Water Supply — Irregular water supply"),
    ("C005", "Water Supply — Water quality concern"),
    ("C006", "Sanitation and Waste — Missed waste collection"),
    ("C007", "Sanitation and Waste — Open dumping / litter"),
    ("C008", "Drainage and Flooding — Blocked drainage"),
    ("C009", "Street Lighting and Electricity — Streetlight not working"),
    ("C010", "Street Lighting and Electricity — Exposed wire / electrical hazard"),
    ("C011", "Public Health Services — Public health centre facility issue"),
    ("C012", "Public Health Services — Unsafe public sanitation condition"),
    ("C013", "Revenue and Land Records — Delayed certificate / record service"),
    ("C014", "Revenue and Land Records — Land record correction request"),
    ("C015", "Rural Civic Services — Gram panchayat service issue"),
    ("C016", "Municipal Civic Services — Public park / public space maintenance"),
    ("C017", "Women and Child Welfare — Women safety / harassment concern"),
    ("C018", "Women and Child Welfare — Child safety / protection concern"),
    ("C019", "Social Welfare — Welfare scheme application delay"),
    ("C020", "Education — Government school infrastructure issue"),
    ("C021", "Transport — Bus stop / public transport facility issue"),
    ("C022", "Agriculture — Agricultural extension service request"),
    ("C023", "Agriculture — Irrigation support / canal maintenance"),
    ("C024", "Animal Husbandry — Veterinary service access issue"),
    ("C025", "Food and Civil Supplies — Ration shop service grievance"),
    ("C026", "Public Safety — Threat / immediate public safety concern"),
    ("C027", "Disaster Management — Localised flooding / storm damage"),
    ("C028", "District Coordination — Complaint routed to wrong department"),
    ("C029", "District Coordination — Repeated unresolved civic issue"),
    ("C030", "Public Health Services — Confidential medical-service access concern"),
]


@router.get("/talukas")
def talukas() -> dict:
    return {"talukas": TALUKAS}


@router.get("/categories")
def categories() -> dict:
    return {
        "categories": [
            {"category_id": cid, "label": label, "sensitive": cid in _SENSITIVE}
            for cid, label in _CATEGORY_LABELS
        ]
    }


__all__ = ["router", "TALUKAS"]
