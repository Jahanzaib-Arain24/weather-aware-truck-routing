"""Pure corridor point generation, 49-hour slicing, and risk grid logic for heatmap."""

from datetime import datetime, timedelta, timezone
import math
import time
from typing import Any, Callable

from trucking.services.geo import haversine_miles, interpolate_point_at_mile
from trucking.services.risk import classify

HOURS_WINDOW = 49
DEFAULT_SPACING_MI = 25.0
DEFAULT_LATERAL_OFFSET_MI = 12.0
DEFAULT_MAX_POINTS = 150
SPACING_LADDER_MI: tuple[float, ...] = (25.0, 35.0, 50.0, 75.0, 100.0, 150.0, 200.0, 300.0, 500.0)

INTENSITY_BY_LEVEL: dict[str, float] = {
    "low": 0.05,
    "moderate": 0.30,
    "high": 0.55,
    "severe": 0.80,
    "no_travel": 1.0,
}


def compute_cumulative_miles(coordinates: list[list[float]]) -> list[float]:
    """Compute cumulative haversine miles along a [lng, lat] polyline."""
    if not coordinates:
        return []
    cum = [0.0]
    for i in range(1, len(coordinates)):
        lng0, lat0 = coordinates[i - 1]
        lng1, lat1 = coordinates[i]
        cum.append(cum[-1] + haversine_miles(float(lat0), float(lng0), float(lat1), float(lng1)))
    return cum


def _sample_route_corridor(
    coordinates: list[list[float]],
    spacing_mi: float,
    lateral_offset_mi: float,
) -> list[tuple[float, float]]:
    """Sample center and +/- lateral_offset_mi perpendicular points along one route."""
    if len(coordinates) < 2:
        return [(float(coordinates[0][1]), float(coordinates[0][0]))] if coordinates else []

    cum_miles = compute_cumulative_miles(coordinates)
    total_mi = cum_miles[-1]
    if total_mi <= 0.0:
        return [(float(coordinates[0][1]), float(coordinates[0][0]))]

    dummy_secs = [0.0] * len(coordinates)
    mile_stops: list[float] = []
    mile = 0.0
    while mile < total_mi - 0.01:
        mile_stops.append(mile)
        mile += spacing_mi
    mile_stops.append(total_mi)

    delta_mi = min(5.0, max(0.5, total_mi * 0.02))
    raw_points: list[tuple[float, float]] = []

    for stop_mi in mile_stops:
        lat, lng, _ = interpolate_point_at_mile(coordinates, cum_miles, dummy_secs, stop_mi)
        raw_points.append((lat, lng))

        if lateral_offset_mi <= 0.0:
            continue

        lat_a, lng_a, _ = interpolate_point_at_mile(
            coordinates, cum_miles, dummy_secs, max(0.0, stop_mi - delta_mi)
        )
        lat_b, lng_b, _ = interpolate_point_at_mile(
            coordinates, cum_miles, dummy_secs, min(total_mi, stop_mi + delta_mi)
        )

        cos_lat = max(0.2, math.cos(math.radians(lat)))
        tx = (lng_b - lng_a) * 69.0 * cos_lat
        ty = (lat_b - lat_a) * 69.0
        t_len = math.hypot(tx, ty)
        if t_len == 0.0:
            continue

        nx = -ty / t_len
        ny = tx / t_len
        dlat = (ny * lateral_offset_mi) / 69.0
        dlng = (nx * lateral_offset_mi) / (69.0 * cos_lat)
        raw_points.append((lat + dlat, lng + dlng))
        raw_points.append((lat - dlat, lng - dlng))

    return raw_points


def _dedupe_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Deduplicate (lat, lng) points using 3-decimal rounding while preserving order."""
    return list(dict.fromkeys((round(float(lat), 3), round(float(lng), 3)) for lat, lng in points))


def generate_corridor_points(
    routes: list[dict[str, Any]],
    spacing_mi: float = DEFAULT_SPACING_MI,
    lateral_offset_mi: float = DEFAULT_LATERAL_OFFSET_MI,
    max_points: int = DEFAULT_MAX_POINTS,
) -> list[tuple[float, float]]:
    """Generate deduplicated corridor points across routes, increasing spacing to stay <= max_points."""
    spacings = [s for s in SPACING_LADDER_MI if s >= spacing_mi]
    if not spacings:
        spacings = [spacing_mi]

    deduped: list[tuple[float, float]] = []
    for step in spacings:
        collected: list[tuple[float, float]] = []
        for route in routes:
            collected.extend(
                _sample_route_corridor(route["coordinates"], step, lateral_offset_mi)
            )
        deduped = _dedupe_points(collected)
        if len(deduped) <= max_points:
            return deduped

    # Fallback if routes are extraordinarily long beyond 500 mi spacing.
    step = spacings[-1] * 1.5
    while len(deduped) > max_points and step < 10_000.0:
        collected = []
        for route in routes:
            collected.extend(_sample_route_corridor(route["coordinates"], step, lateral_offset_mi))
        deduped = _dedupe_points(collected)
        step *= 1.5

    return deduped


def required_forecast_days(now_utc: datetime) -> int:
    """Compute Open-Meteo forecast_days (2..7) from UTC midnight needed to cover 49 hours from now_utc."""
    now_hour = now_utc.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    today_midnight = now_hour.replace(hour=0)
    end_utc = now_hour + timedelta(hours=HOURS_WINDOW - 1)
    days_needed = (end_utc.date() - today_midnight.date()).days + 1
    return max(2, min(7, days_needed))


def _find_slice_start(hourly_times: list[str], now_hour: datetime) -> int | None:
    """Return the index in hourly_times corresponding to now_hour, or None if not covered."""
    if not hourly_times:
        return None
    first_time = datetime.fromisoformat(hourly_times[0]).replace(tzinfo=timezone.utc)
    delta_hours = (now_hour - first_time).total_seconds() / 3600.0
    idx = int(round(delta_hours))
    if idx < 0 or idx + HOURS_WINDOW > len(hourly_times):
        return None
    return idx


def _classify_point_window(
    hourly: dict[str, Any] | None,
    now_hour: datetime,
    load_lb: float,
) -> tuple[list[float | None], list[str | None], bool]:
    """Slice 49 hours from hourly starting at now_hour and classify each hour."""
    if not isinstance(hourly, dict):
        return [None] * HOURS_WINDOW, [None] * HOURS_WINDOW, True

    times = hourly.get("time")
    if not isinstance(times, list):
        return [None] * HOURS_WINDOW, [None] * HOURS_WINDOW, True

    start_idx = _find_slice_start(times, now_hour)
    if start_idx is None:
        return [None] * HOURS_WINDOW, [None] * HOURS_WINDOW, True

    winds = hourly.get("wind_speed_10m") or []
    rains = hourly.get("rain") or []
    showers = hourly.get("showers") or []
    snows = hourly.get("snowfall") or []
    needed_len = start_idx + HOURS_WINDOW
    if min(len(winds), len(rains), len(showers), len(snows)) < needed_len:
        return [None] * HOURS_WINDOW, [None] * HOURS_WINDOW, True

    intensities: list[float | None] = []
    levels: list[str | None] = []
    has_missing = False

    for h in range(start_idx, needed_len):
        w, r, sh, sn = winds[h], rains[h], showers[h], snows[h]
        if any(v is None or float(v) < 0.0 for v in (w, r, sh, sn)):
            intensities.append(None)
            levels.append(None)
            has_missing = True
            continue

        result = classify(float(w), float(r) + float(sh), float(sn), load_lb)
        lvl = result["level"]
        levels.append(lvl)
        intensities.append(round(INTENSITY_BY_LEVEL[lvl], 2))

    return intensities, levels, has_missing


def compute_heatmap_grid(
    points: list[tuple[float, float]],
    series_map: dict[tuple[float, float], dict[str, Any] | None],
    load_lb: float,
    now_utc: datetime,
) -> dict[str, Any]:
    """Build the 49-hour heatmap grid payload from corridor points and hourly weather series."""
    now_hour = now_utc.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    points_out: list[dict[str, Any]] = []
    unavailable_points = 0

    for lat, lng in points:
        key = (round(float(lat), 3), round(float(lng), 3))
        hourly = series_map.get(key)
        if hourly is None:
            hourly = series_map.get((lat, lng))

        intensities, levels, is_unavail = _classify_point_window(hourly, now_hour, load_lb)
        if is_unavail:
            unavailable_points += 1

        points_out.append(
            {
                "lat": lat,
                "lng": lng,
                "intensity": intensities,
                "level": levels,
            }
        )

    return {
        "start_time": now_hour.isoformat(),
        "hours": HOURS_WINDOW,
        "points": points_out,
        "unavailable_points": unavailable_points,
    }


def generate_heatmap(
    routes: list[dict[str, Any]],
    load_lb: float,
    now_utc: datetime | None = None,
    fetch_series_fn: Callable[..., dict[tuple[float, float], dict[str, Any] | None]] | None = None,
) -> dict[str, Any]:
    """Generate a stateless 49-hour corridor risk heatmap for 1-3 routes."""
    t_total = time.perf_counter()
    current_hour = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(
        minute=0, second=0, microsecond=0
    )

    t0 = time.perf_counter()
    points = generate_corridor_points(routes)
    corridor_ms = (time.perf_counter() - t0) * 1000.0

    end_utc = current_hour + timedelta(hours=HOURS_WINDOW - 1)
    days = required_forecast_days(current_hour)
    required_until = {pt: end_utc for pt in points}

    if fetch_series_fn is None:
        from trucking.services.weather import fetch_hourly_series

        fetch_series_fn = fetch_hourly_series

    t1 = time.perf_counter()
    series_map = fetch_series_fn(
        points,
        forecast_days=days,
        required_until_by_coord=required_until,
    )
    weather_ms = (time.perf_counter() - t1) * 1000.0

    t2 = time.perf_counter()
    grid = compute_heatmap_grid(points, series_map, load_lb, current_hour)
    classify_ms = (time.perf_counter() - t2) * 1000.0
    total_ms = (time.perf_counter() - t_total) * 1000.0

    return {
        **grid,
        "meta": {
            "timings_ms": {
                "corridor": round(corridor_ms, 1),
                "weather": round(weather_ms, 1),
                "classify": round(classify_ms, 1),
                "total": round(total_ms, 1),
            },
            "point_count": len(grid["points"]),
        },
    }
