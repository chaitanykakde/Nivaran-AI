"""Nanded-district GPS helpers. Exact coordinates are always stored."""

from __future__ import annotations

from nivaran_catalog.talukas import TALUKA_IDS, taluka_id_for_name

# Approximate district bounding box: min_lat, min_lng, max_lat, max_lng.
NANDED_BBOX = (18.40, 76.80, 19.95, 78.35)

# Approximate taluka centroids used only to resolve taluka_id from a GPS pin.
TALUKA_CENTROIDS: dict[str, tuple[float, float]] = {
    "Ardhapur": (19.28, 77.38),
    "Bhokar": (19.22, 77.67),
    "Biloli": (18.77, 77.73),
    "Degloor": (18.55, 77.58),
    "Dharmabad": (18.89, 77.85),
    "Hadgaon": (19.50, 77.66),
    "Himayatnagar": (19.43, 77.85),
    "Kandhar": (18.87, 77.20),
    "Kinwat": (19.63, 78.20),
    "Loha": (18.95, 77.12),
    "Mahur": (19.83, 77.92),
    "Mudkhed": (19.16, 77.50),
    "Mukhed": (18.70, 77.37),
    "Naigaon": (18.85, 77.53),
    "Nanded": (19.15, 77.32),
    "Umri": (19.04, 77.65),
}


def inside_nanded(latitude: float, longitude: float) -> bool:
    min_lat, min_lng, max_lat, max_lng = NANDED_BBOX
    return min_lat <= latitude <= max_lat and min_lng <= longitude <= max_lng


def nearest_taluka(latitude: float, longitude: float) -> tuple[str, str] | None:
    if not inside_nanded(latitude, longitude):
        return None
    best_name = None
    best_dist = None
    for name, (lat, lng) in TALUKA_CENTROIDS.items():
        dist = (latitude - lat) ** 2 + (longitude - lng) ** 2
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_name = name
    if not best_name:
        return None
    return best_name, taluka_id_for_name(best_name) or TALUKA_IDS[best_name]


__all__ = ["NANDED_BBOX", "TALUKA_CENTROIDS", "inside_nanded", "nearest_taluka"]
