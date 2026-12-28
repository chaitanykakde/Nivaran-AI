"""Resolve an explicitly shared incident pin to a nearby street address."""

import logging
import math
import os
from functools import lru_cache

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)
PLACE_TYPES = ("Street", "Intersection", "PointAddress", "InterpolatedAddress")


@lru_cache(maxsize=1)
def _places_client():
    return boto3.client(
        "geo-places",
        region_name=os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-south-1",
        config=Config(connect_timeout=1, read_timeout=2, retries={"total_max_attempts": 1}),
    )


def _nominatim_address(
    latitude: float, longitude: float, lang: str | None, *, layer: str = "address,poi",
) -> str | None:
    endpoint = os.environ.get("NIVARAN_NOMINATIM_URL", "").strip()
    if not endpoint:
        return None
    try:
        response = httpx.get(
            f"{endpoint.rstrip('/')}/reverse",
            params={"lat": latitude, "lon": longitude, "zoom": 18, "format": "jsonv2", "addressdetails": 1, "layer": layer},
            headers={
                "User-Agent": "NivaranAI (+https://github.com/chaitanykakde/Nivaran-AI)",
                "Accept-Language": lang if lang in {"en", "hi", "mr"} else "en",
            },
            timeout=2.5,
        )
        response.raise_for_status()
        result = response.json()
        address = result["address"]
        dlat = math.radians(float(result["lat"]) - latitude)
        dlon = math.radians(float(result["lon"]) - longitude) * math.cos(math.radians(latitude))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Incident OSM lookup unavailable (%s)", type(exc).__name__)
        return None

    if address.get("country_code") != "in":
        return None
    if not math.hypot(dlat, dlon) * 6_371_000 <= 75:
        # The combined layer can return an unrelated POI. Try the address index
        # directly before concluding that this pin has no nearby address.
        return _nominatim_address(latitude, longitude, lang, layer="address") if layer == "address,poi" else None
    road = address.get("road") or address.get("pedestrian")
    if not road and result.get("category") == "highway" and result.get("type") in {
        "primary", "secondary", "tertiary", "residential", "living_street", "unclassified", "pedestrian",
    }:
        road = result.get("name")
    landmark = result.get("name") if result.get("type") in {
        "hospital", "school", "station", "bus_station", "university", "place_of_worship",
    } else None
    if not road and not landmark:
        return _nominatim_address(latitude, longitude, lang, layer="poi") if layer != "poi" else None
    settlement = address.get("city") or address.get("town") or address.get("village")
    district = address.get("state_district")
    state = address.get("state")
    # The district-sized extract can omit enclosing boundaries. Use the
    # verified Nanded city and county pairing for its known parent divisions.
    if settlement == address.get("county") and settlement in {"Nanded", "नांदेड", "नांदेड़"}:
        district = district or {
            "en": "Nanded District", "mr": "नांदेड जिल्हा", "hi": "नांदेड़ ज़िला",
        }.get(lang, "Nanded District")
        state = state or ("महाराष्ट्र" if lang in {"mr", "hi"} else "Maharashtra")
    components = (
        landmark, road, address.get("neighbourhood") or address.get("suburb"),
        settlement, district, state, address.get("postcode"),
    )
    return ", ".join(dict.fromkeys(component for component in components if component))[:160]


def reverse_geocode(latitude: float, longitude: float, accuracy: float | None, lang: str | None) -> str | None:
    if os.environ.get("NIVARAN_REVERSE_GEOCODING") != "1":
        return None
    if accuracy is not None and (not math.isfinite(accuracy) or not 0 <= accuracy <= 100):
        return None
    osm_address = _nominatim_address(latitude, longitude, lang)
    if osm_address or os.environ.get("NIVARAN_AMAZON_LOCATION_FALLBACK") == "0":
        return osm_address
    try:
        results = _places_client().reverse_geocode(
            QueryPosition=[longitude, latitude],
            QueryRadius=100,
            MaxResults=5,
            Filter={"IncludePlaceTypes": list(PLACE_TYPES)},
            Language=lang if lang in {"en", "hi", "mr"} else "en",
            IntendedUse="Storage",
        )["ResultItems"]
    except (BotoCoreError, ClientError, KeyError) as exc:
        logger.warning("Incident reverse geocoding unavailable (%s)", type(exc).__name__)
        return None

    street_address = None
    nearby_junction = None
    for result in results:
        address = result.get("Address") or {}
        distance = result.get("Distance")
        if (result.get("PlaceType") not in PLACE_TYPES or not isinstance(distance, (int, float))
            or not 0 <= distance <= 100 or (address.get("Country") or {}).get("Code3") != "IND"):
            continue

        place_type = result["PlaceType"]
        street = address.get("Street")
        if place_type == "Intersection" and distance <= 40 and address.get("Label"):
            nearby_junction = nearby_junction or address["Label"]
        if street and not street_address:
            number = address.get("AddressNumber")
            # Only add a mapped street number when both the pin and match are precise.
            if number and place_type == "PointAddress" and accuracy is not None and accuracy <= 20 and distance <= 15:
                street = f"{number} {street}"
            components = (
                street, address.get("SubDistrict"), address.get("District"), address.get("Locality"),
                (address.get("Region") or {}).get("Name"), address.get("PostalCode"),
            )
            street_address = ", ".join(dict.fromkeys(component for component in components if component))
    # An intersection provides a useful public reference when the map has no street address.
    description = street_address or nearby_junction
    return description[:160] if description else None
