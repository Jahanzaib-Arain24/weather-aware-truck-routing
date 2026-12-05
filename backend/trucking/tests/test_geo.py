"""Unit tests for pure geographic and polyline helpers (written before implementation)."""

import math

import pytest

from trucking.services.geo import (
    EARTH_RADIUS_MILES,
    backtracking_fraction,
    haversine_miles,
    interpolate_point_at_mile,
    line_offset_via_points,
    offset_via_points,
    route_overlap_ratio,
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


def test_offset_via_points_east_west_produces_six_north_south_points() -> None:
    """Straight east-west route produces 6 perpendicular North/South via-points at target offset."""
    coords = [[-94.0, 40.0], [-86.0, 40.0]]
    total_mi = haversine_miles(40.0, -94.0, 40.0, -86.0)
    cum_miles = [0.0, total_mi]
    expected_offset = min(120.0, max(25.0, total_mi * 0.08))

    vias = offset_via_points(coords, cum_miles)
    assert len(vias) == 6

    north = [v for v in vias if v["lat"] > 40.0]
    south = [v for v in vias if v["lat"] < 40.0]
    assert len(north) == 3
    assert len(south) == 3

    for pt in vias:
        dist_from_line = haversine_miles(40.0, pt["lng"], pt["lat"], pt["lng"])
        assert dist_from_line == pytest.approx(expected_offset, rel=0.05)


def test_route_overlap_ratio_is_directional() -> None:
    """Overlap ratio measures how much of candidate lies within 3 mi of existing route."""
    short_coords = [[-90.0, 40.0], [-89.0, 40.0]]
    short_miles = [0.0, haversine_miles(40.0, -90.0, 40.0, -89.0)]

    long_coords = [[-90.0, 40.0], [-87.0, 40.0]]
    long_miles = [0.0, haversine_miles(40.0, -90.0, 40.0, -87.0)]

    # Short route is 100% covered by long route, but long route is only ~1/3 covered by short.
    assert route_overlap_ratio(short_coords, short_miles, long_coords, long_miles) == pytest.approx(1.0)
    assert route_overlap_ratio(long_coords, long_miles, short_coords, short_miles) < 0.5

    # Parallel route ~35 miles north has 0% overlap.
    north_coords = [[-90.0, 40.5], [-87.0, 40.5]]
    assert route_overlap_ratio(north_coords, long_miles, long_coords, long_miles) == 0.0


def test_backtracking_fraction_detects_loop_moving_away_from_dest() -> None:
    """Backtracking fraction exceeds 0.10 when route loops back toward origin."""
    # Goes from -90 -> -88 (dest at -88), but detours backward to -91 in the middle
    straight_coords = [[-90.0, 40.0], [-88.0, 40.0]]
    straight_miles = [0.0, haversine_miles(40.0, -90.0, 40.0, -88.0)]
    assert backtracking_fraction(straight_coords, straight_miles) == 0.0

    loop_coords = [[-90.0, 40.0], [-89.0, 40.0], [-91.0, 40.0], [-88.0, 40.0]]
    loop_miles = [0.0]
    for i in range(1, len(loop_coords)):
        d = haversine_miles(
            loop_coords[i - 1][1], loop_coords[i - 1][0],
            loop_coords[i][1], loop_coords[i][0],
        )
        loop_miles.append(loop_miles[-1] + d)
    assert backtracking_fraction(loop_coords, loop_miles) > 0.10


def test_line_offset_via_points_east_west_waves() -> None:
    """Straight-line via points produce Wave 1 (3 pts) and Wave 2 (3 pts) perpendicular."""
    origin = {"lat": 40.0, "lng": -94.0}
    dest = {"lat": 40.0, "lng": -86.0}
    straight_mi = haversine_miles(40.0, -94.0, 40.0, -86.0)
    expected_offset = min(120.0, max(25.0, straight_mi * 0.08))

    wave1 = line_offset_via_points(origin, dest, wave=1)
    wave2 = line_offset_via_points(origin, dest, wave=2)

    assert len(wave1) == 3
    assert len(wave2) == 3
    # Wave 1: 50% (+ and -), 35% (+) -> 2 North, 1 South
    assert sum(1 for p in wave1 if p["lat"] > 40.0) == 2
    assert sum(1 for p in wave1 if p["lat"] < 40.0) == 1
    # Wave 2: 65% (+ and -), 35% (-) -> 1 North, 2 South
    assert sum(1 for p in wave2 if p["lat"] > 40.0) == 1
    assert sum(1 for p in wave2 if p["lat"] < 40.0) == 2

    for pt in wave1 + wave2:
        dist = haversine_miles(40.0, pt["lng"], pt["lat"], pt["lng"])
        assert dist == pytest.approx(expected_offset, rel=0.05)
