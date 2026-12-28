"""Google Geocoding v4 lookup for transient, attributed address suggestions."""

import json
import logging
import os
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)
_SCOPE = "https://www.googleapis.com/auth/maps-platform.geocode.location"


@lru_cache(maxsize=1)
def _credentials():
    from google.oauth2.service_account import Credentials

    filename = os.environ.get("NIVARAN_GOOGLE_GEOCODING_CREDENTIALS_FILE")
    parameter = os.environ.get("NIVARAN_GOOGLE_GEOCODING_SSM_PARAMETER")
    if filename:
        identity = json.loads(Path(filename).read_text())
    elif parameter:
        import boto3

        ssm = boto3.client("ssm", region_name=os.environ.get("AWS_REGION") or "ap-south-1")
        identity = json.loads(ssm.get_parameter(Name=parameter, WithDecryption=True)["Parameter"]["Value"])
    else:
        raise ValueError("Missing credentials for Google Geocoding")
    return Credentials.from_service_account_info(identity, scopes=[_SCOPE])


def describe_pin(record: dict) -> str | None:
    """Street address for an officer who already has access to this case.

    Looked up when the case is opened and never stored. Protected reports are
    not sent to Google.
    """
    protected = record.get("sensitive") or record.get("identity_hiding") or record.get("privacy_mode") == "MASKED_RELAY"
    latitude, longitude = record.get("latitude"), record.get("longitude")
    if (protected or record.get("address") or latitude is None or longitude is None
        or os.environ.get("NIVARAN_GEOCODER") != "google"):
        return None
    return _pin_address(round(float(latitude), 6), round(float(longitude), 6))


def _pin_address(latitude: float, longitude: float) -> str | None:
    return suggest_address(latitude, longitude, "en")


def suggest_address(latitude: float, longitude: float, language: str | None) -> str | None:
    from botocore.exceptions import BotoCoreError, ClientError
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import AuthorizedSession
    from requests import RequestException

    try:
        with AuthorizedSession(_credentials(), refresh_timeout=3) as session:
            response = session.get(
                "https://geocode.googleapis.com/v4/geocode/location",
                params={
                    "location.latitude": latitude,
                    "location.longitude": longitude,
                    "languageCode": language if language in {"mr", "hi"} else "en",
                },
                headers={"X-Goog-FieldMask": "results.formattedAddress,results.addressComponents"},
                timeout=4,
            )
            response.raise_for_status()
            results = response.json().get("results", [])
    except (BotoCoreError, ClientError, GoogleAuthError, RequestException, OSError, ValueError, KeyError) as exc:
        logger.warning("Google address suggestion unavailable (%s)", type(exc).__name__)
        return None

    for result in results:
        components = result.get("addressComponents", [])
        has_street = any("route" in part.get("types", []) for part in components)
        is_india = any(
            "country" in part.get("types", []) and part.get("shortText") == "IN" for part in components
        )
        address = result.get("formattedAddress")
        if has_street and is_india and isinstance(address, str) and address.strip():
            return address
    return None
