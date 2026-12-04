"""Routing providers (Mapbox Directions v5 and OSRM fallback) with caching."""

from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import os
from typing import Any

from django.core.cache import cache
import requests

from trucking.services.geo import (
    backtracking_fraction,
    haversine_miles,
    offset_via_points,
    route_overlap_ratio,
)

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344
REQUEST_TIMEOUT = (5, 15)  # (connect_s, read_s)
ROUTING_CACHE_TTL = 600  # 10 minutes
MAPBOX_DIRECTIONS_URL = "https://api.mapbox.com/directions/v5/mapbox/driving"
OSRM_DIRECTIONS_URL = "https://router.project-osrm.org/route/v1/driving"


class RoutingError(Exception):
    """Raised when route lookup fails or returns no valid routes."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class RoutingProvider(ABC):
    """Interface for third-party driving route providers."""

    name: str

    @abstractmethod
    def get_routes(
        self,
        origin: dict[str, float],
        destination: dict[str, float],
    ) -> list[dict[str, Any]]:
        """Return up to 3 normalized routes ordered fastest-first."""

    @abstractmethod
    def get_route_via(
        self,
        origin: dict[str, float],
        via: dict[str, float],
        destination: dict[str, float],
    ) -> dict[str, Any] | None:
        """Fetch a single route passing through an intermediate via-point."""


def _http_get_with_retry(
    url: str,
    params: dict[str, Any],
    provider_label: str,
) -> requests.Response:
    """Execute GET with (5s, 15s) timeout and a single retry on 5xx responses."""
    for attempt in range(2):
        try:
            resp = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        except requests.Timeout as exc:
            logger.warning("%s routing request timed out", provider_label)
            raise RoutingError(
                f"{provider_label} routing request timed out. Please try again.",
                status_code=504,
            ) from exc
        except requests.RequestException as exc:
            logger.warning("%s routing request failed: %s", provider_label, type(exc).__name__)
            raise RoutingError(
                f"{provider_label} routing request failed due to a network error.",
                status_code=502,
            ) from exc

        if resp.status_code in (401, 403):
            logger.error("%s routing authentication failed (HTTP %s)", provider_label, resp.status_code)
            raise RoutingError(
                f"{provider_label} API authentication failed. Check server token configuration.",
                status_code=502,
            )
        if resp.status_code == 429:
            logger.warning("%s routing rate limit exceeded (HTTP 429)", provider_label)
            raise RoutingError(
                f"{provider_label} routing rate limit exceeded. Please wait and retry.",
                status_code=429,
            )
        if resp.status_code >= 500:
            if attempt == 0:
                logger.warning("%s returned HTTP %s; retrying once", provider_label, resp.status_code)
                continue
            logger.error("%s routing server error (HTTP %s)", provider_label, resp.status_code)
            raise RoutingError(
                f"{provider_label} routing service is temporarily unavailable.",
                status_code=502,
            )
        if resp.status_code >= 400:
            logger.warning("%s routing returned HTTP %s", provider_label, resp.status_code)
            raise RoutingError(
                f"{provider_label} could not compute routes for the given locations.",
                status_code=400,
            )
        return resp

    raise RoutingError(f"{provider_label} routing service is unavailable.", status_code=502)


def _extract_summary(raw_route: dict[str, Any], route_index: int) -> str:
    """Build a readable route summary from legs[].summary with a Route N fallback."""
    parts = [
        leg.get("summary", "").strip()
        for leg in raw_route.get("legs", [])
        if isinstance(leg, dict) and leg.get("summary", "").strip()
    ]
    if not parts:
        return f"Route {route_index}"
    joined = " / ".join(dict.fromkeys(parts))
    return joined if joined.lower().startswith("via ") else f"via {joined}"


def _build_cumulative_arrays(
    coordinates: list[list[float]],
    legs: list[dict[str, Any]],
    total_distance_m: float,
    total_duration_s: float,
) -> tuple[list[float], list[float]]:
    """Build cumulative_miles and cumulative_seconds aligned to coordinates."""
    n = len(coordinates)
    seg_distances_m: list[float] = []
    seg_durations_s: list[float] = []

    for leg in legs:
        ann = leg.get("annotation") if isinstance(leg, dict) else None
        if isinstance(ann, dict) and "distance" in ann and "duration" in ann:
            seg_distances_m.extend(ann["distance"])
            seg_durations_s.extend(ann["duration"])

    if len(seg_distances_m) == n - 1 and len(seg_durations_s) == n - 1:
        cum_miles = [0.0]
        cum_seconds = [0.0]
        for dist_m, dur_s in zip(seg_distances_m, seg_durations_s):
            cum_miles.append(cum_miles[-1] + max(0.0, float(dist_m)) / METERS_PER_MILE)
            cum_seconds.append(cum_seconds[-1] + max(0.0, float(dur_s)))
        return cum_miles, cum_seconds

    # Fallback when annotations are missing: compute segment miles via haversine
    # and distribute total_duration_s proportionally to segment distance.
    seg_miles = [
        haversine_miles(
            coordinates[i - 1][1],
            coordinates[i - 1][0],
            coordinates[i][1],
            coordinates[i][0],
        )
        for i in range(1, n)
    ]
    raw_total_mi = sum(seg_miles)
    target_total_mi = total_distance_m / METERS_PER_MILE

    cum_miles = [0.0]
    cum_seconds = [0.0]
    for sm in seg_miles:
        frac = (sm / raw_total_mi) if raw_total_mi > 0 else (1.0 / max(1, n - 1))
        cum_miles.append(cum_miles[-1] + target_total_mi * frac)
        cum_seconds.append(cum_seconds[-1] + total_duration_s * frac)
    return cum_miles, cum_seconds


def _is_valid_normalized_route(route: dict[str, Any]) -> bool:
    """Verify normalized route geometry, monotonic arrays, and positive totals."""
    coords = route["coordinates"]
    miles = route["cumulative_miles"]
    secs = route["cumulative_seconds"]
    if len(coords) < 2 or not (len(coords) == len(miles) == len(secs)):
        return False
    if route["distance_mi"] <= 0 or route["duration_min"] <= 0:
        return False
    if any(miles[i] < miles[i - 1] for i in range(1, len(miles))):
        return False
    if any(secs[i] < secs[i - 1] for i in range(1, len(secs))):
        return False
    return True


def _normalize_routes(
    raw_routes: list[dict[str, Any]],
    provider_name: str,
    source: str = "provider_alternative",
) -> list[dict[str, Any]]:
    """Sort raw routes fastest-first, normalize fields, and validate each route."""
    sorted_raw = sorted(raw_routes, key=lambda r: float(r.get("duration", 0.0)))[:3]
    normalized: list[dict[str, Any]] = []

    for idx, raw in enumerate(sorted_raw, start=1):
        coords = raw.get("geometry", {}).get("coordinates", [])
        total_dist_m = float(raw.get("distance", 0.0))
        total_dur_s = float(raw.get("duration", 0.0))
        legs = raw.get("legs", [])

        cum_miles, cum_seconds = _build_cumulative_arrays(
            coords,
            legs,
            total_dist_m,
            total_dur_s,
        )
        candidate = {
            "id": f"route-{len(normalized) + 1}",
            "summary": _extract_summary(raw, idx),
            "distance_mi": round(total_dist_m / METERS_PER_MILE, 2),
            "duration_min": round(total_dur_s / 60.0, 2),
            "coordinates": coords,
            "cumulative_miles": cum_miles,
            "cumulative_seconds": cum_seconds,
            "provider": provider_name,
            "source": source,
        }
        if _is_valid_normalized_route(candidate):
            normalized.append(candidate)
        else:
            logger.warning("Skipped malformed route from %s provider", provider_name)

    return normalized


class MapboxProvider(RoutingProvider):
    """Mapbox Directions API v5 provider."""

    name = "mapbox"

    def __init__(self, token: str) -> None:
        if not token:
            raise RoutingError("Mapbox token is required.", status_code=500)
        self._token = token

    def get_routes(
        self,
        origin: dict[str, float],
        destination: dict[str, float],
    ) -> list[dict[str, Any]]:
        """Fetch and normalize up to 3 routes from Mapbox Directions v5."""
        coord_str = f"{origin['lng']},{origin['lat']};{destination['lng']},{destination['lat']}"
        url = f"{MAPBOX_DIRECTIONS_URL}/{coord_str}"
        params = {
            "alternatives": "true",
            "geometries": "geojson",
            "overview": "full",
            "annotations": "distance,duration",
            "access_token": self._token,
        }
        resp = _http_get_with_retry(url, params, "Mapbox")
        data = resp.json()

        if data.get("code") not in (None, "Ok") or not data.get("routes"):
            raise RoutingError("No route found between origin and destination.", status_code=404)

        routes = _normalize_routes(data["routes"], self.name, source="provider_alternative")
        if not routes:
            raise RoutingError("No valid routes returned by Mapbox.", status_code=502)
        return routes

    def get_route_via(
        self,
        origin: dict[str, float],
        via: dict[str, float],
        destination: dict[str, float],
    ) -> dict[str, Any] | None:
        """Fetch a single Mapbox route through an intermediate via-point."""
        coord_str = (
            f"{origin['lng']},{origin['lat']};"
            f"{via['lng']},{via['lat']};"
            f"{destination['lng']},{destination['lat']}"
        )
        url = f"{MAPBOX_DIRECTIONS_URL}/{coord_str}"
        params = {
            "alternatives": "false",
            "geometries": "geojson",
            "overview": "full",
            "annotations": "distance,duration",
            "access_token": self._token,
        }
        resp = _http_get_with_retry(url, params, "Mapbox")
        data = resp.json()
        if data.get("code") not in (None, "Ok") or not data.get("routes"):
            return None
        routes = _normalize_routes(data["routes"][:1], self.name, source="generated_via")
        return routes[0] if routes else None


class OsrmProvider(RoutingProvider):
    """Public OSRM demo server fallback provider (best-effort only)."""

    name = "osrm"

    def get_routes(
        self,
        origin: dict[str, float],
        destination: dict[str, float],
    ) -> list[dict[str, Any]]:
        """Fetch and normalize up to 3 routes from OSRM."""
        coord_str = f"{origin['lng']},{origin['lat']};{destination['lng']},{destination['lat']}"
        url = f"{OSRM_DIRECTIONS_URL}/{coord_str}"
        params = {
            "alternatives": "3",
            "geometries": "geojson",
            "overview": "full",
            "annotations": "distance,duration",
        }
        resp = _http_get_with_retry(url, params, "OSRM")
        data = resp.json()

        if data.get("code") != "Ok" or not data.get("routes"):
            raise RoutingError("No route found between origin and destination.", status_code=404)

        routes = _normalize_routes(data["routes"], self.name, source="provider_alternative")
        if not routes:
            raise RoutingError("No valid routes returned by OSRM.", status_code=502)
        return routes

    def get_route_via(
        self,
        origin: dict[str, float],
        via: dict[str, float],
        destination: dict[str, float],
    ) -> dict[str, Any] | None:
        """Fetch a single OSRM route through an intermediate via-point."""
        coord_str = (
            f"{origin['lng']},{origin['lat']};"
            f"{via['lng']},{via['lat']};"
            f"{destination['lng']},{destination['lat']}"
        )
        url = f"{OSRM_DIRECTIONS_URL}/{coord_str}"
        params = {
            "alternatives": "false",
            "geometries": "geojson",
            "overview": "full",
            "annotations": "distance,duration",
        }
        resp = _http_get_with_retry(url, params, "OSRM")
        data = resp.json()
        if data.get("code") != "Ok" or not data.get("routes"):
            return None
        routes = _normalize_routes(data["routes"][:1], self.name, source="generated_via")
        return routes[0] if routes else None


def _route_cache_key(
    provider_name: str,
    origin: dict[str, float],
    destination: dict[str, float],
) -> str:
    """Build a 4-decimal rounded cache key for route lookups."""
    return (
        f"routes:{provider_name}:"
        f"{round(origin['lat'], 4)},{round(origin['lng'], 4)}:"
        f"{round(destination['lat'], 4)},{round(destination['lng'], 4)}"
    )


def _max_overlap_with_routes(
    candidate: dict[str, Any],
    existing_routes: list[dict[str, Any]],
) -> float:
    """Return highest overlap ratio between candidate and any existing route."""
    if not existing_routes:
        return 0.0
    return max(
        route_overlap_ratio(
            candidate["coordinates"],
            candidate["cumulative_miles"],
            ex["coordinates"],
            ex["cumulative_miles"],
        )
        for ex in existing_routes
    )


def ensure_three_routes(
    provider: RoutingProvider,
    origin: dict[str, float],
    destination: dict[str, float],
    initial_routes: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Ensure up to 3 distinct routes by generating perpendicular via-point candidates if < 3."""
    if len(initial_routes) >= 3 or not initial_routes:
        return initial_routes[:3], []

    accepted = list(initial_routes)
    fastest = accepted[0]
    fastest_dist = fastest["distance_mi"]
    via_points = offset_via_points(fastest["coordinates"], fastest["cumulative_miles"])
    diagnostics: list[str] = []

    raw_candidates: list[tuple[dict[str, float], dict[str, Any]]] = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        future_map = {
            executor.submit(provider.get_route_via, origin, via, destination): via
            for via in via_points
        }
        for future in as_completed(future_map):
            via = future_map[future]
            label = f"via ({via['lat']:.2f}, {via['lng']:.2f})"
            try:
                cand = future.result()
            except RoutingError:
                diagnostics.append(f"{label}: skipped (provider error)")
                continue
            except Exception:
                diagnostics.append(f"{label}: skipped (unexpected error)")
                continue
            if cand is None:
                diagnostics.append(f"{label}: skipped (no route)")
                continue
            raw_candidates.append((via, cand))

    survivors: list[tuple[dict[str, float], dict[str, Any]]] = []
    for via, cand in raw_candidates:
        label = f"via ({via['lat']:.2f}, {via['lng']:.2f})"
        dist_ratio = cand["distance_mi"] / fastest_dist
        if dist_ratio > 1.35:
            diagnostics.append(f"{label}: rejected (distance {dist_ratio:.2f}x > 1.35x)")
            continue
        bt = backtracking_fraction(cand["coordinates"], cand["cumulative_miles"])
        if bt > 0.10:
            diagnostics.append(f"{label}: rejected (backtracking {bt * 100:.0f}% > 10%)")
            continue
        overlap = _max_overlap_with_routes(cand, accepted)
        if overlap > 0.80:
            diagnostics.append(f"{label}: rejected (overlap {overlap * 100:.0f}% > 80%)")
            continue
        survivors.append((via, cand))

    # Greedy selection: pick shortest surviving candidate, then re-check remaining against it.
    survivors.sort(key=lambda item: item[1]["distance_mi"])
    for via, cand in survivors:
        label = f"via ({via['lat']:.2f}, {via['lng']:.2f})"
        if len(accepted) >= 3:
            diagnostics.append(f"{label}: skipped (3 routes already selected)")
            continue
        overlap = _max_overlap_with_routes(cand, accepted)
        if overlap > 0.80:
            diagnostics.append(
                f"{label}: rejected (overlap {overlap * 100:.0f}% with selected route)"
            )
            continue
        accepted.append(cand)
        diagnostics.append(
            f"{label}: accepted ({cand['distance_mi']:.1f} mi, overlap {overlap * 100:.0f}%)"
        )

    accepted.sort(key=lambda r: r["duration_min"])
    for idx, route in enumerate(accepted, start=1):
        route["id"] = f"route-{idx}"
        if route["summary"].startswith("Route "):
            route["summary"] = f"Route {idx}"

    return accepted, diagnostics


def get_routes_with_provider(
    origin: dict[str, float],
    destination: dict[str, float],
    mapbox_token: str | None = None,
) -> dict[str, Any]:
    """Fetch cached or live routes using Mapbox, falling back to OSRM when token is absent."""
    token = os.getenv("MAPBOX_TOKEN", "").strip() if mapbox_token is None else mapbox_token.strip()
    warnings: list[str] = []

    if token:
        provider: RoutingProvider = MapboxProvider(token=token)
    else:
        provider = OsrmProvider()
        warnings.append(
            "MAPBOX_TOKEN is not configured; using public OSRM demo server (best-effort only)."
        )

    cache_key = _route_cache_key(provider.name, origin, destination)
    cached = cache.get(cache_key)
    if cached is not None:
        routes = cached["routes"]
        diagnostics = cached["via_diagnostics"]
    else:
        initial_routes = provider.get_routes(origin, destination)
        routes, diagnostics = ensure_three_routes(provider, origin, destination, initial_routes)
        cache.set(
            cache_key,
            {"routes": routes, "via_diagnostics": diagnostics},
            timeout=ROUTING_CACHE_TTL,
        )

    if len(routes) < 3:
        warnings.append(
            f"Provider returned {len(routes)} routes (fewer than 3 distinct routes available)."
        )

    return {
        "routes": routes,
        "routes_returned": len(routes),
        "provider": provider.name,
        "warnings": warnings,
        "via_diagnostics": diagnostics,
    }
