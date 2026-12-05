"""Unit tests for pure heatmap corridor generation, 49h slicing, and risk grid logic."""

from datetime import datetime, timedelta, timezone

import pytest

from trucking.services.geo import haversine_miles
from trucking.services.heatmap import (
    INTENSITY_BY_LEVEL,
    compute_heatmap_grid,
    generate_corridor_points,
    required_forecast_days,
)


def _make_hourly_series(
    start_utc: datetime,
    num_hours: int,
    wind: float = 10.0,
    rain: float = 0.0,
    snow: float = 0.0,
    overrides: dict[int, tuple[float, float, float]] | None = None,
) -> dict:
    """Build a synthetic Open-Meteo hourly dict starting at start_utc."""
    times = [(start_utc + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(num_hours)]
    winds = [wind] * num_hours
    gusts = [wind + 5.0] * num_hours
    rains = [rain] * num_hours
    showers = [0.0] * num_hours
    snows = [snow] * num_hours

    if overrides:
        for idx, (w, r, s) in overrides.items():
            winds[idx] = w
            gusts[idx] = w + 5.0
            rains[idx] = r
            snows[idx] = s

    return {
        "time": times,
        "wind_speed_10m": winds,
        "wind_gusts_10m": gusts,
        "rain": rains,
        "showers": showers,
        "snowfall": snows,
    }


def test_corridor_points_spacing_and_lateral_offsets() -> None:
    """~45-mile route sampled at 25 mi yields 3 stations x 3 offsets (0, +/-12 mi) = 9 points."""
    # ~45 miles east-west at lat 40.0 (0.85 deg lng ~ 44.9 mi)
    routes = [{"id": "r1", "coordinates": [[-90.0, 40.0], [-89.15, 40.0]]}]
    pts = generate_corridor_points(routes, spacing_mi=25.0, lateral_offset_mi=12.0, max_points=150)

    assert len(pts) == 9
    # Origin (40.0, -90.0) and destination (40.0, -89.15) must be present.
    assert any(haversine_miles(lat, lng, 40.0, -90.0) < 0.2 for lat, lng in pts)
    assert any(haversine_miles(lat, lng, 40.0, -89.15) < 0.2 for lat, lng in pts)
    # Lateral offsets at origin should be ~12 miles north and south.
    north_pts = [p for p in pts if abs(p[1] - (-90.0)) < 0.05 and p[0] > 40.05]
    south_pts = [p for p in pts if abs(p[1] - (-90.0)) < 0.05 and p[0] < 39.95]
    assert len(north_pts) == 1
    assert len(south_pts) == 1
    assert haversine_miles(40.0, -90.0, north_pts[0][0], north_pts[0][1]) == pytest.approx(12.0, abs=0.5)
    assert haversine_miles(40.0, -90.0, south_pts[0][0], south_pts[0][1]) == pytest.approx(12.0, abs=0.5)


def test_corridor_points_cap_increases_spacing_and_preserves_endpoints() -> None:
    """Long routes exceeding 150 points increase spacing instead of truncating from the end."""
    # ~1,600 miles total across 3 slightly separated routes
    routes = [
        {"id": "r1", "coordinates": [[-105.0, 40.0], [-95.0, 40.0], [-85.0, 40.0]]},
        {"id": "r2", "coordinates": [[-105.0, 40.0], [-95.0, 41.0], [-85.0, 40.0]]},
        {"id": "r3", "coordinates": [[-105.0, 40.0], [-95.0, 39.0], [-85.0, 40.0]]},
    ]
    pts = generate_corridor_points(routes, spacing_mi=25.0, lateral_offset_mi=12.0, max_points=150)

    assert len(pts) <= 150
    # Both origin (-105, 40) and destination (-85, 40) remain covered.
    assert any(haversine_miles(lat, lng, 40.0, -105.0) < 0.5 for lat, lng in pts)
    assert any(haversine_miles(lat, lng, 40.0, -85.0) < 0.5 for lat, lng in pts)


def test_corridor_points_dedupe_across_three_overlapping_routes() -> None:
    """Three identical/overlapping routes deduplicate to the same point set as one route."""
    coords = [[-90.0, 40.0], [-89.0, 40.0]]
    single = generate_corridor_points([{"id": "r1", "coordinates": coords}])
    triple = generate_corridor_points(
        [
            {"id": "r1", "coordinates": coords},
            {"id": "r2", "coordinates": coords},
            {"id": "r3", "coordinates": coords},
        ]
    )
    assert len(triple) == len(single)


def test_slice_starts_at_current_utc_hour_and_covers_49_hours() -> None:
    """Slicing starts at current UTC hour and spans 49 hours within dynamic forecast_days."""
    today_midnight = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)
    now_utc = datetime(2026, 12, 5, 23, 0, tzinfo=timezone.utc)

    days = required_forecast_days(now_utc)
    assert days >= 3  # 23:00 + 48h = day+2 23:00 -> needs 3 forecast_days from midnight

    series = _make_hourly_series(
        today_midnight,
        num_hours=days * 24,
        wind=10.0,
        overrides={23: (30.0, 0.0, 0.0), 23 + 48: (50.0, 0.0, 0.0)},
    )
    pt = (40.0, -90.0)
    grid = compute_heatmap_grid([pt], {pt: series}, load_lb=20_000, now_utc=now_utc)

    assert grid["start_time"] == now_utc.isoformat()
    assert grid["hours"] == 49
    assert len(grid["points"]) == 1
    levels = grid["points"][0]["level"]
    intensities = grid["points"][0]["intensity"]
    assert len(levels) == 49
    assert len(intensities) == 49
    assert levels[0] == "moderate"  # hour 23 (current UTC hour): 30 mph wind
    assert levels[48] == "severe"   # hour 23+48: 50 mph wind at 20,000 lb


def test_intensity_mapping_all_levels() -> None:
    """All 5 risk levels map to exact 2-decimal intensity values."""
    now_utc = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    series = _make_hourly_series(
        now_utc,
        num_hours=49,
        wind=10.0,
        overrides={
            0: (10.0, 0.0, 0.0),   # low -> 0.05
            1: (28.0, 0.0, 0.0),   # moderate -> 0.30
            2: (38.0, 0.0, 0.0),   # high -> 0.55 (at 20k lb)
            3: (48.0, 0.0, 0.0),   # severe -> 0.80 (at 20k lb)
            4: (60.0, 0.0, 0.0),   # no_travel -> 1.0
        },
    )
    pt = (40.0, -90.0)
    grid = compute_heatmap_grid([pt], {pt: series}, load_lb=20_000, now_utc=now_utc)

    levels = grid["points"][0]["level"]
    intensities = grid["points"][0]["intensity"]
    assert levels[:5] == ["low", "moderate", "high", "severe", "no_travel"]
    assert intensities[:5] == [0.05, 0.3, 0.55, 0.8, 1.0]
    assert INTENSITY_BY_LEVEL == {
        "low": 0.05,
        "moderate": 0.30,
        "high": 0.55,
        "severe": 0.80,
        "no_travel": 1.0,
    }


def test_load_weight_affects_risk_at_35_to_44_mph_wind() -> None:
    """38 mph wind is High at <=40k lb and Severe at >40k lb (e.g. 42k and 80k lb)."""
    now_utc = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    series = _make_hourly_series(now_utc, num_hours=49, wind=38.0)
    pt = (40.0, -90.0)

    light = compute_heatmap_grid([pt], {pt: series}, load_lb=35_000, now_utc=now_utc)
    med = compute_heatmap_grid([pt], {pt: series}, load_lb=42_000, now_utc=now_utc)
    heavy = compute_heatmap_grid([pt], {pt: series}, load_lb=80_000, now_utc=now_utc)

    assert light["points"][0]["level"][0] == "high"
    assert light["points"][0]["intensity"][0] == 0.55
    assert med["points"][0]["level"][0] == "severe"
    assert med["points"][0]["intensity"][0] == 0.8
    assert heavy["points"][0]["level"][0] == "severe"
    assert heavy["points"][0]["intensity"][0] == 0.8


def test_unavailable_point_returns_nulls_and_increments_count() -> None:
    """Missing weather series produces null level/intensity (never silent low) and increments unavailable_points."""
    now_utc = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    pt_ok = (40.0, -90.0)
    pt_bad = (41.0, -90.0)
    series_ok = _make_hourly_series(now_utc, num_hours=49, wind=10.0)

    grid = compute_heatmap_grid(
        [pt_ok, pt_bad],
        {pt_ok: series_ok, pt_bad: None},
        load_lb=42_000,
        now_utc=now_utc,
    )

    assert grid["unavailable_points"] == 1
    assert grid["points"][0]["level"][0] == "low"
    assert grid["points"][1]["level"] == [None] * 49
    assert grid["points"][1]["intensity"] == [None] * 49
