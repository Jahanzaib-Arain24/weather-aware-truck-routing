"""Unit tests for checkpoint sampling, owned miles, and ETA calculation."""

from datetime import datetime, timedelta, timezone

import pytest

from trucking.services.sampling import sample_route_checkpoints


def _make_route(total_miles: float, total_seconds: float) -> dict:
    """Build a synthetic straight-line route with uniform speed."""
    return {
        "id": "route-1",
        "summary": "Synthetic I-80",
        "distance_mi": total_miles,
        "duration_min": total_seconds / 60.0,
        "coordinates": [[-90.0, 40.0], [-88.0, 40.0]],
        "cumulative_miles": [0.0, total_miles],
        "cumulative_seconds": [0.0, total_seconds],
    }


@pytest.mark.parametrize(
    ("interval_miles", "expected_miles"),
    [
        (10, [0.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]),
        (25, [0.0, 25.0, 50.0, 75.0, 100.0]),
        (50, [0.0, 50.0, 100.0]),
    ],
)
def test_checkpoint_counts_and_miles_for_100_mile_route(
    interval_miles: int,
    expected_miles: list[float],
) -> None:
    """100-mile route produces exact checkpoints for 10/25/50 without duplicating 100."""
    route = _make_route(100.0, 6000.0)
    dep = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)

    checkpoints = sample_route_checkpoints(route, dep, interval_miles)

    assert [cp["mile"] for cp in checkpoints] == expected_miles
    assert sum(cp["owned_miles"] for cp in checkpoints) == pytest.approx(100.0)


def test_non_multiple_route_includes_destination_without_duplicate() -> None:
    """110-mile route with 25-mile interval ends at 110 and sums owned_miles to 110."""
    route = _make_route(110.0, 6600.0)
    dep = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)

    checkpoints = sample_route_checkpoints(route, dep, 25)

    assert [cp["mile"] for cp in checkpoints] == [0.0, 25.0, 50.0, 75.0, 100.0, 110.0]
    assert [cp["owned_miles"] for cp in checkpoints] == pytest.approx(
        [12.5, 25.0, 25.0, 25.0, 17.5, 5.0]
    )
    assert sum(cp["owned_miles"] for cp in checkpoints) == pytest.approx(110.0)


def test_short_route_smaller_than_interval_gives_origin_and_destination() -> None:
    """Route shorter than interval still produces origin and destination checkpoints."""
    route = _make_route(12.0, 720.0)
    dep = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)

    checkpoints = sample_route_checkpoints(route, dep, 25)

    assert [cp["mile"] for cp in checkpoints] == [0.0, 12.0]
    assert [cp["owned_miles"] for cp in checkpoints] == pytest.approx([6.0, 6.0])
    assert sum(cp["owned_miles"] for cp in checkpoints) == pytest.approx(12.0)


def test_float_epsilon_avoids_duplicate_near_exact_multiple() -> None:
    """Route length 100.0000001 with 25-mile interval does not duplicate final checkpoint."""
    total = 100.0000001
    route = _make_route(total, 6000.0)
    dep = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)

    checkpoints = sample_route_checkpoints(route, dep, 25)

    assert len(checkpoints) == 5
    assert checkpoints[-1]["mile"] == pytest.approx(total)
    assert sum(cp["owned_miles"] for cp in checkpoints) == pytest.approx(total)


def test_variable_speed_eta_interpolates_from_cumulative_seconds() -> None:
    """ETA uses cumulative_seconds (not uniform speed) when route speed varies."""
    route = {
        "id": "route-var",
        "summary": "Variable speed route",
        "distance_mi": 100.0,
        "duration_min": 180.0,
        "coordinates": [[-90.0, 40.0], [-89.0, 40.0], [-88.0, 40.0]],
        "cumulative_miles": [0.0, 50.0, 100.0],
        # First 50 mi in 1 hour (3600 s); next 50 mi in 2 hours (7200 s)
        "cumulative_seconds": [0.0, 3600.0, 10800.0],
    }
    dep = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)

    checkpoints = sample_route_checkpoints(route, dep, 25)
    by_mile = {cp["mile"]: cp for cp in checkpoints}

    assert by_mile[0.0]["eta"] == dep
    assert by_mile[25.0]["eta"] == dep + timedelta(minutes=30)
    assert by_mile[50.0]["eta"] == dep + timedelta(hours=1)
    assert by_mile[75.0]["eta"] == dep + timedelta(hours=2)
    assert by_mile[100.0]["eta"] == dep + timedelta(hours=3)


def test_validation_rejects_naive_datetime_and_non_positive_interval() -> None:
    """Naive departure_utc and interval_miles <= 0 raise ValueError."""
    route = _make_route(100.0, 6000.0)
    naive_dep = datetime(2026, 12, 6, 14, 0)
    aware_dep = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="timezone-aware"):
        sample_route_checkpoints(route, naive_dep, 25)

    with pytest.raises(ValueError, match="positive"):
        sample_route_checkpoints(route, aware_dep, 0)

    with pytest.raises(ValueError, match="positive"):
        sample_route_checkpoints(route, aware_dep, -10)
