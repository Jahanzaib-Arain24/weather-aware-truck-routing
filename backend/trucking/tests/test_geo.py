"""Unit tests for pure geographic and polyline helpers (written before implementation)."""

import math

import pytest

from trucking.services.geo import (
    EARTH_RADIUS_MILES,
    haversine_miles,
    interpolate_point_at_mile,
    simplify_polyline,
)


def test_haversine_same_point_is_zero() -> None:
    """Distance between identical coordinates is zero."""
    assert haversine_miles(41.88, -87.63, 41.88, -87.63) == 0.0


def test_haversine_uses_earth_radius_3958_8() -> None:
    """One degree of latitude matches arc length with Earth radius 3958.8 miles."""
    expected = EARTH_RADIUS_MILES * math.radians(1.0)
    assert EARTH_RADIUS_MILES == 3958.8
    assert haversine_miles(40.0, -90.0, 41.0, -90.0) == pytest.approx(expected, rel=1e-6)


def test_interpolate_two_point_polyline_and_endpoints() -> None:
    """Two-point polyline interpolates endpoints and midpoint accurately."""
    coords = [[-90.0, 40.0], [-88.0, 42.0]]
    cum_miles = [0.0, 100.0]
    cum_seconds = [0.0, 3600.0]

    assert interpolate_point_at_mile(coords, cum_miles, cum_seconds, 0.0) == (40.0, -90.0, 0.0)
    assert interpolate_point_at_mile(coords, cum_miles, cum_seconds, 100.0) == (42.0, -88.0, 3600.0)

    lat, lng, sec = interpolate_point_at_mile(coords, cum_miles, cum_seconds, 25.0)
    assert lat == pytest.approx(40.5)
    assert lng == pytest.approx(-89.5)
    assert sec == pytest.approx(900.0)


def test_interpolate_clamps_out_of_bounds_target_mile() -> None:
    """Target miles below 0 or above total clamp cleanly without crashing."""
    coords = [[-90.0, 40.0], [-89.0, 41.0]]
    cum_miles = [0.0, 50.0]
    cum_seconds = [0.0, 1800.0]

    assert interpolate_point_at_mile(coords, cum_miles, cum_seconds, -10.0) == (40.0, -90.0, 0.0)
    assert interpolate_point_at_mile(coords, cum_miles, cum_seconds, 999.0) == (41.0, -89.0, 1800.0)


def test_interpolate_handles_zero_length_segment() -> None:
    """Consecutive duplicate vertices do not cause division by zero."""
    coords = [[-90.0, 40.0], [-90.0, 40.0], [-89.0, 41.0]]
    cum_miles = [0.0, 0.0, 50.0]
    cum_seconds = [0.0, 0.0, 1800.0]

    lat, lng, sec = interpolate_point_at_mile(coords, cum_miles, cum_seconds, 0.0)
    assert (lat, lng, sec) == (40.0, -90.0, 0.0)

    lat2, lng2, sec2 = interpolate_point_at_mile(coords, cum_miles, cum_seconds, 25.0)
    assert lat2 == pytest.approx(40.5)
    assert lng2 == pytest.approx(-89.5)
    assert sec2 == pytest.approx(900.0)


def test_simplify_polyline_preserves_endpoints_and_caps_20k_points() -> None:
    """Iterative Douglas-Peucker reduces 20,000 points to <= 1500 without recursion error."""
    coords = [[-100.0 + i * 0.001, 40.0 + math.sin(i * 0.05) * 0.5] for i in range(20_000)]
    simplified = simplify_polyline(coords, max_points=1500)

    assert len(simplified) <= 1500
    assert simplified[0] == coords[0]
    assert simplified[-1] == coords[-1]


def test_simplify_polyline_keeps_small_polylines_unchanged() -> None:
    """Polylines already at or below max_points are returned with endpoints intact."""
    coords = [[-90.0, 40.0], [-89.5, 40.5], [-89.0, 41.0]]
    simplified = simplify_polyline(coords, max_points=1500)
    assert simplified == coords
