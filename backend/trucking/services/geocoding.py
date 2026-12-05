"""US-only geocoding service using Mapbox Geocoding v6 with Nominatim fallback."""

import hashlib
import logging
import os
from typing import Any

from django.core.cache import cache
import requests

logger = logging.getLogger(__name__)

MAPBOX_GEOCODE_V6_URL = "https://api.mapbox.com/search/geocode/v6/forward"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
REQUEST_TIMEOUT = (5, 15)
GEOCODE_CACHE_TTL = 600  # 10 minutes
MAX_RESULTS = 5


class GeocodingError(Exception):
    """Raised when geocoding fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def _request_json(
    url: str,
    params: dict[str, Any],
    provider_label: str,
    headers: dict[str, str] | None = None,
) -> Any:
    """Execute GET with timeout and 1 retry on 5xx, without leaking tokens."""
    for attempt in range(2):
        try:
            resp = requests.get(
                url,
                params=params,
                headers=headers or {},
                timeout=REQUEST_TIMEOUT,
            )
        except requests.Timeout as exc:
            logger.warning("%s geocoding timed out", provider_label)
            raise GeocodingError(f"{provider_label} geocoding timed out.", status_code=504) from exc
        except requests.RequestException as exc:
            logger.warning("%s geocoding failed: %s", provider_label, type(exc).__name__)
            raise GeocodingError(f"{provider_label} geocoding network error.", status_code=502) from exc

        if resp.status_code in (401, 403):
            logger.error("%s geocoding auth failed (HTTP %s)", provider_label, resp.status_code)
            raise GeocodingError(
                f"{provider_label} API authentication failed.",
                status_code=502,
            )
        if resp.status_code == 429:
            logger.warning("%s geocoding rate limit exceeded", provider_label)
            raise GeocodingError(
                f"{provider_label} geocoding rate limit exceeded.",
                status_code=429,
            )
        if resp.status_code >= 500:
            if attempt == 0:
                continue
            raise GeocodingError(
                f"{provider_label} geocoding service unavailable.",
                status_code=502,
            )
        if resp.status_code >= 400:
            raise GeocodingError(
                f"{provider_label} geocoding request was rejected.",
                status_code=400,
            )
        return resp.json()

    raise GeocodingError(f"{provider_label} geocoding service unavailable.", status_code=502)


def _format_mapbox_label(props: dict[str, Any]) -> str:
    """Extract a readable US place label from Mapbox Geocoding v6 properties."""
    full_address = props.get("full_address")
    if isinstance(full_address, str) and full_address.strip():
        return full_address.strip()
    name = (props.get("name_preferred") or props.get("name") or "").strip()
    place = (props.get("place_formatted") or "").strip()
    if name and place:
        return f"{name}, {place}"
    return name or place or "Unknown location"


def geocode_query(
    query: str,
    mapbox_token: str | None = None,
) -> list[dict[str, Any]]:
    """Geocode a US location query into up to 5 [{label, lat, lng}] results."""
    cleaned = query.strip()
    if not cleaned:
        return []

    token = os.getenv("MAPBOX_TOKEN", "").strip() if mapbox_token is None else mapbox_token.strip()
    provider_name = "mapbox" if token else "nominatim"
    query_hash = hashlib.sha256(cleaned.lower().encode("utf-8")).hexdigest()[:16]
    cache_key = f"geocode_{provider_name}_{query_hash}"

    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    if token:
        data = _request_json(
            MAPBOX_GEOCODE_V6_URL,
            params={
                "q": cleaned,
                "country": "us",
                "limit": MAX_RESULTS,
                "access_token": token,
            },
            provider_label="Mapbox",
        )
        results = []
        for feature in data.get("features", [])[:MAX_RESULTS]:
            coords = feature.get("geometry", {}).get("coordinates", [])
            if len(coords) < 2:
                continue
            results.append(
                {
                    "label": _format_mapbox_label(feature.get("properties", {})),
                    "lat": float(coords[1]),
                    "lng": float(coords[0]),
                }
            )
    else:
        data = _request_json(
            NOMINATIM_URL,
            params={
                "q": cleaned,
                "countrycodes": "us",
                "limit": MAX_RESULTS,
                "format": "jsonv2",
            },
            headers={"User-Agent": "SpotterWeatherTruckRouting/1.0"},
            provider_label="Nominatim",
        )
        results = [
            {
                "label": item.get("display_name", "Unknown location"),
                "lat": float(item["lat"]),
                "lng": float(item["lon"]),
            }
            for item in data[:MAX_RESULTS]
        ]

    cache.set(cache_key, results, timeout=GEOCODE_CACHE_TTL)
    return results
