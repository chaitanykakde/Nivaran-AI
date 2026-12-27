"""Resolve a human category label from a category_id.

Used to backfill the public Track API's ``category_label`` when a grievance row
stored a ``category_id`` but an empty label (e.g. GRV with C009 and no label).
Prefers the live catalog (CatalogProvider); falls back to a static canonical
map so it works offline / in tests without a DB.
"""

from __future__ import annotations

# Canonical C001–C030 labels (match grievance_category_master).
_STATIC: dict[str, str] = {
    "C001": "Roads and Infrastructure / Potholes / damaged roads",
    "C002": "Roads and Infrastructure / Footpath / sidewalk damage",
    "C003": "Water Supply / Pipeline leakage",
    "C004": "Water Supply / Irregular water supply",
    "C005": "Water Supply / Water quality concern",
    "C006": "Sanitation and Waste / Missed waste collection",
    "C007": "Sanitation and Waste / Open dumping / litter",
    "C008": "Drainage and Flooding / Blocked drainage",
    "C009": "Street Lighting and Electricity / Streetlight not working",
    "C010": "Street Lighting and Electricity / Exposed wire / electrical hazard",
    "C011": "Public Health Services / Public health centre facility issue",
    "C012": "Public Health Services / Unsafe public sanitation condition",
    "C013": "Revenue and Land Records / Delayed certificate / record service",
    "C014": "Revenue and Land Records / Land record correction request",
    "C015": "Rural Civic Services / Gram panchayat service issue",
    "C016": "Municipal Civic Services / Public park / public space maintenance",
    "C017": "Women and Child Welfare / Women safety / harassment concern",
    "C018": "Women and Child Welfare / Child safety / protection concern",
    "C019": "Social Welfare / Welfare scheme application delay",
    "C020": "Education / Government school infrastructure issue",
    "C021": "Transport / Bus stop / public transport facility issue",
    "C022": "Agriculture / Agricultural extension service request",
    "C023": "Agriculture / Irrigation support / canal maintenance",
    "C024": "Animal Husbandry / Veterinary service access issue",
    "C025": "Food and Civil Supplies / Ration shop service grievance",
    "C026": "Public Safety / Threat / immediate public safety concern",
    "C027": "Disaster Management / Localised flooding / storm damage",
    "C028": "District Coordination / Complaint routed to wrong department",
    "C029": "District Coordination / Repeated unresolved civic issue",
    "C030": "Public Health Services / Confidential medical-service access concern",
}

_cache: dict[str, str] | None = None


def _load_catalog() -> dict[str, str]:
    try:
        import catalog_path  # noqa: F401  (adds nivaran_catalog to the path)
        from nivaran_catalog import CatalogProvider

        cp = CatalogProvider()
        cp.reload()
        out: dict[str, str] = {}
        for c in cp.list_categories():
            label = getattr(c, "category_name", None) or getattr(c, "category", None)
            sub = getattr(c, "subcategory", None)
            if label and sub:
                label = f"{label} / {sub}"
            if label:
                out[c.category_id] = label
        return out or dict(_STATIC)
    except Exception:
        return dict(_STATIC)


def label_for(category_id: str | None) -> str | None:
    """Return a human label for the category_id, or None if unknown."""
    if not category_id:
        return None
    global _cache
    if _cache is None:
        _cache = _load_catalog()
    return _cache.get(category_id) or _STATIC.get(category_id)


__all__ = ["label_for"]
