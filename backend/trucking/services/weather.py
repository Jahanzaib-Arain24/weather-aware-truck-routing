"""Open-Meteo weather service with deduplication, batching, caching, and ETA lookup."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import logging
import math
from typing import Any

from django.core.cache import cache
import requests

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
BATCH_SIZE = 50
MAX_WORKERS = 5
REQUEST_TIMEOUT_SECONDS = 10
WEATHER_CACHE_TTL = 1800  # 30 minutes
REQUIRED_HOURLY_FIELDS = (
    "wind_speed_10m",
    "wind_gusts_10m",
    "rain",
    "showers",
    "snowfall",
)


def _round_coord(lat: float, lng: float) -> tuple[float, float]:
    """Round coordinates to 3 decimal places for deduplication and caching."""
    return (round(float(lat), 3), round(float(lng), 3))


def _cache_key(rlat: float, rlng: float) -> str:
    """Build a memcached-safe cache key for a rounded coordinate."""
    return f"weather_v1_{rlat}_{rlng}"


def select_hour_index(eta_utc: datetime, hourly_times: list[str]) -> tuple[int, bool]:
    """Pick the hourly index nearest to eta_utc and return (index, forecast_extrapolated).

    Uses the first element of `hourly_times` (naive UTC ISO string) as reference.
    Half-hour ties (.5) round up to the next hour (e.g., 14:30 -> 15:00).
    ETAs before the first hour clamp to index 0 (not extrapolated);
    ETAs beyond the last hour clamp to the last index with forecast_extrapolated=True.
    """
    if not hourly_times:
        raise ValueError("hourly_times must be non-empty")

    first_time = datetime.fromisoformat(hourly_times[0]).replace(tzinfo=timezone.utc)
    eta = eta_utc.astimezone(timezone.utc)
    delta_hours = (eta - first_time).total_seconds() / 3600.0
    raw_idx = int(math.floor(delta_hours + 0.5))

    if raw_idx < 0:
        return 0, False
    if raw_idx >= len(hourly_times):
        return len(hourly_times) - 1, True
    return raw_idx, False


def _is_valid_hourly_block(hourly: Any) -> bool:
    """Validate that an Open-Meteo hourly block has matching array lengths."""
    if not isinstance(hourly, dict):
        return False
    times = hourly.get("time")
    if not isinstance(times, list) or not times:
        return False
    n = len(times)
    for field in REQUIRED_HOURLY_FIELDS:
        arr = hourly.get(field)
        if not isinstance(arr, list) or len(arr) < n:
            return False
    return True


def _fetch_chunk(
    chunk: list[tuple[float, float]],
    forecast_days: int = 7,
) -> list[dict[str, Any] | None]:
    """Fetch one batch of up to 50 coordinates from Open-Meteo with 1 retry on transient failure."""
    params = {
        "latitude": ",".join(str(lat) for lat, _ in chunk),
        "longitude": ",".join(str(lng) for _, lng in chunk),
        "hourly": ",".join(REQUIRED_HOURLY_FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "forecast_days": forecast_days,
    }

    for attempt in range(2):
        try:
            resp = requests.get(OPEN_METEO_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        except (requests.Timeout, requests.RequestException) as exc:
            if attempt == 0:
                logger.warning("Open-Meteo request failed (%s); retrying once", type(exc).__name__)
                continue
            logger.error("Open-Meteo batch failed after retry (%s)", type(exc).__name__)
            return [None] * len(chunk)

        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            if retry_after:
                logger.warning("Open-Meteo rate limit (HTTP 429, Retry-After=%s)", retry_after)
            else:
                logger.warning("Open-Meteo rate limit (HTTP 429)")
            return [None] * len(chunk)

        if resp.status_code >= 500:
            if attempt == 0:
                logger.warning("Open-Meteo HTTP %s; retrying once", resp.status_code)
                continue
            logger.error("Open-Meteo HTTP %s after retry", resp.status_code)
            return [None] * len(chunk)

        if resp.status_code >= 400:
            logger.warning("Open-Meteo rejected batch with HTTP %s", resp.status_code)
            return [None] * len(chunk)

        data = resp.json()
        if len(chunk) == 1 and isinstance(data, dict):
            items = [data]
        elif isinstance(data, list) and len(data) == len(chunk):
            items = data
        else:
            logger.warning("Unexpected Open-Meteo response shape for batch of %d", len(chunk))
            return [None] * len(chunk)

        # Map strictly by request order (never trust Open-Meteo's grid-snapped lat/lng).
        results: list[dict[str, Any] | None] = []
        for item in items:
            hourly = item.get("hourly") if isinstance(item, dict) else None
            results.append(hourly if _is_valid_hourly_block(hourly) else None)
        return results

    return [None] * len(chunk)


def _series_covers_eta(hourly: dict[str, Any], required_until: datetime | None) -> bool:
    """Return True if cached hourly series covers required_until (within 30 min)."""
    if required_until is None:
        return True
    times = hourly.get("time") or []
    if not times:
        return False
    last_time = datetime.fromisoformat(times[-1]).replace(tzinfo=timezone.utc)
    return required_until.astimezone(timezone.utc) <= last_time + timedelta(minutes=30)


def fetch_hourly_series(
    coords: list[tuple[float, float]],
    forecast_days: int = 7,
    required_until_by_coord: dict[tuple[float, float], datetime] | None = None,
) -> dict[tuple[float, float], dict[str, Any] | None]:
    """Fetch and cache hourly weather series for (lat, lng) coordinates."""
    unique_keys: list[tuple[float, float]] = list(
        dict.fromkeys(_round_coord(lat, lng) for lat, lng in coords)
    )
    series_map: dict[tuple[float, float], dict[str, Any] | None] = {}
    missing: list[tuple[float, float]] = []

    for key in unique_keys:
        cached = cache.get(_cache_key(key[0], key[1]))
        req_until = required_until_by_coord.get(key) if required_until_by_coord else None
        if cached is not None and _series_covers_eta(cached, req_until):
            series_map[key] = cached
        else:
            missing.append(key)

    if not missing:
        return series_map

    chunks = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(chunks))) as executor:
        future_to_chunk = {
            executor.submit(_fetch_chunk, ch, forecast_days): ch for ch in chunks
        }
        for future in as_completed(future_to_chunk):
            chunk = future_to_chunk[future]
            try:
                chunk_results = future.result()
            except Exception as exc:
                logger.error("Unexpected weather batch error: %s", type(exc).__name__)
                chunk_results = [None] * len(chunk)

            for key, hourly in zip(chunk, chunk_results):
                series_map[key] = hourly
                if hourly is not None:
                    cache.set(_cache_key(key[0], key[1]), hourly, timeout=WEATHER_CACHE_TTL)

    return series_map


def _unavailable_weather() -> dict[str, Any]:
    """Return standard unavailable weather payload."""
    return {
        "weather": None,
        "forecast_time": None,
        "forecast_extrapolated": False,
        "weather_unavailable": True,
    }


def extract_weather_at_eta(
    hourly: dict[str, Any] | None,
    eta_utc: datetime,
) -> dict[str, Any]:
    """Extract weather values at the hour nearest to eta_utc from a cached hourly series."""
    if hourly is None or not _is_valid_hourly_block(hourly):
        return _unavailable_weather()

    idx, extrapolated = select_hour_index(eta_utc, hourly["time"])
    wind = hourly["wind_speed_10m"][idx]
    gust = hourly["wind_gusts_10m"][idx]
    rain = hourly["rain"][idx]
    showers = hourly["showers"][idx]
    snow = hourly["snowfall"][idx]

    values = (wind, gust, rain, showers, snow)
    if any(v is None or float(v) < 0.0 for v in values):
        return _unavailable_weather()

    return {
        "weather": {
            "wind_mph": round(float(wind), 2),
            "gust_mph": round(float(gust), 2),
            "rain_in_hr": round(float(rain) + float(showers), 3),
            "snow_in_hr": round(float(snow), 3),
        },
        "forecast_time": hourly["time"][idx],
        "forecast_extrapolated": extrapolated,
        "weather_unavailable": False,
    }


def attach_weather(
    checkpoints: list[dict[str, Any]],
    forecast_days: int = 7,
) -> list[dict[str, Any]]:
    """Attach ETA-matched weather data to each sampled checkpoint."""
    if not checkpoints:
        return []

    required_until: dict[tuple[float, float], datetime] = {}
    for cp in checkpoints:
        key = _round_coord(cp["lat"], cp["lng"])
        eta = cp["eta"]
        if key not in required_until or eta > required_until[key]:
            required_until[key] = eta

    series_map = fetch_hourly_series(
        [(cp["lat"], cp["lng"]) for cp in checkpoints],
        forecast_days=forecast_days,
        required_until_by_coord=required_until,
    )
    enriched: list[dict[str, Any]] = []

    for cp in checkpoints:
        key = _round_coord(cp["lat"], cp["lng"])
        weather_info = extract_weather_at_eta(series_map.get(key), cp["eta"])
        enriched.append({**cp, **weather_info})

    return enriched
