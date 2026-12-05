"""Unit tests for pure route metrics, ranking, and explanation templates."""

import pytest

from trucking.services.recommend import (
    build_explanation,
    compute_route_metrics,
    rank_routes,
)


def _cp(mile: float, owned: float, level: str | None, score: int | None, unavailable: bool = False) -> dict:
    """Build a classified checkpoint stub for recommendation tests."""
    return {
        "mile": mile,
        "owned_miles": owned,
        "weather_unavailable": unavailable,
        "risk": {
            "level": level,
            "score": score,
            "reason": "unavailable" if unavailable else f"level={level}",
        },
    }


def test_hand_calculated_metrics_100_mile_route() -> None:
    """Hand-calculated 100-mi / 25-mi route: low, high, severe, low, low -> avg_risk 2.25."""
    route = {"id": "route-1", "distance_mi": 100.0, "duration_min": 90.0}
    checkpoints = [
        _cp(0.0, 12.5, "low", 1),
        _cp(25.0, 25.0, "high", 3),
        _cp(50.0, 25.0, "severe", 4),
        _cp(75.0, 25.0, "low", 1),
        _cp(100.0, 12.5, "low", 1),
    ]

    metrics = compute_route_metrics(route, checkpoints)
    assert metrics["low_miles"] == 50.0
    assert metrics["moderate_miles"] == 0.0
    assert metrics["high_miles"] == 25.0
    assert metrics["severe_miles"] == 25.0
    assert metrics["no_travel_miles"] == 0.0
    assert metrics["unknown_miles"] == 0.0
    assert metrics["weather_coverage_pct"] == 100.0
    assert metrics["avg_risk"] == pytest.approx(2.25)
    assert metrics["worst_level"] == "severe"


def test_unknown_miles_excluded_from_avg_risk_and_not_treated_as_low() -> None:
    """Weather-unavailable checkpoint goes to unknown_miles and is excluded from avg_risk weight."""
    route = {"id": "route-1", "distance_mi": 100.0, "duration_min": 90.0}
    checkpoints = [
        _cp(0.0, 12.5, "low", 1),
        _cp(25.0, 25.0, None, None, unavailable=True),
        _cp(50.0, 25.0, "severe", 4),
        _cp(75.0, 25.0, "low", 1),
        _cp(100.0, 12.5, "low", 1),
    ]

    metrics = compute_route_metrics(route, checkpoints)
    assert metrics["low_miles"] == 50.0
    assert metrics["severe_miles"] == 25.0
    assert metrics["unknown_miles"] == 25.0
    assert metrics["weather_coverage_pct"] == 75.0
    # (12.5*1 + 25*4 + 25*1 + 12.5*1) / 75.0 = 150 / 75 = 2.0
    assert metrics["avg_risk"] == pytest.approx(2.0)
    total = (
        metrics["low_miles"]
        + metrics["moderate_miles"]
        + metrics["high_miles"]
        + metrics["severe_miles"]
        + metrics["no_travel_miles"]
        + metrics["unknown_miles"]
    )
    assert total == pytest.approx(100.0)


def _route_with_metrics(
    rid: str,
    summary: str,
    duration_min: float,
    no_travel: float = 0.0,
    severe: float = 0.0,
    high: float = 0.0,
    avg_risk: float = 1.0,
    unknown: float = 0.0,
) -> dict:
    """Helper to build a route dict with precomputed metrics for ranking tests."""
    return {
        "id": rid,
        "summary": summary,
        "distance_mi": 100.0,
        "duration_min": duration_min,
        "metrics": {
            "no_travel_miles": no_travel,
            "severe_miles": severe,
            "high_miles": high,
            "moderate_miles": 0.0,
            "low_miles": max(0.0, 100.0 - no_travel - severe - high - unknown),
            "unknown_miles": unknown,
            "weather_coverage_pct": round(100.0 - unknown, 1),
            "avg_risk": avg_risk,
            "worst_level": "no_travel" if no_travel > 0 else ("severe" if severe > 0 else ("high" if high > 0 else "low")),
        },
    }


def test_rank_severe_0_high_30_beats_severe_5_high_0() -> None:
    """Route A (0 severe, 30 high) beats Route B (5 severe, 0 high)."""
    a = _route_with_metrics("route-a", "via I-80", 120.0, severe=0.0, high=30.0, avg_risk=2.0)
    b = _route_with_metrics("route-b", "via I-70", 100.0, severe=5.0, high=0.0, avg_risk=1.5)

    ranked = rank_routes([b, a])
    assert ranked[0]["id"] == "route-a"
    assert ranked[0]["rank"] == 1
    assert ranked[0]["recommended"] is True
    assert ranked[1]["rank"] == 2
    assert ranked[1]["recommended"] is False


def test_rank_equal_severe_and_high_uses_avg_risk_then_duration() -> None:
    """Equal severe & high -> lower avg_risk wins; all equal -> shorter duration wins."""
    r1 = _route_with_metrics("r1", "via A", 110.0, severe=0.0, high=10.0, avg_risk=1.8)
    r2 = _route_with_metrics("r2", "via B", 100.0, severe=0.0, high=10.0, avg_risk=2.2)
    ranked = rank_routes([r2, r1])
    assert ranked[0]["id"] == "r1"

    d1 = _route_with_metrics("d1", "via Fast", 95.0, severe=0.0, high=10.0, avg_risk=1.8)
    d2 = _route_with_metrics("d2", "via Slow", 115.0, severe=0.0, high=10.0, avg_risk=1.8)
    ranked_dur = rank_routes([d2, d1])
    assert ranked_dur[0]["id"] == "d1"


def test_rank_no_travel_ranks_below_any_without() -> None:
    """Route with any no_travel_miles ranks below every route without no_travel_miles."""
    bad = _route_with_metrics("bad", "via I-80", 80.0, no_travel=5.0, severe=0.0, high=0.0, avg_risk=1.2)
    ok = _route_with_metrics("ok", "via I-70", 150.0, no_travel=0.0, severe=40.0, high=20.0, avg_risk=3.5)
    ranked = rank_routes([bad, ok])
    assert [r["id"] for r in ranked] == ["ok", "bad"]


def test_rank_single_route_and_stable_ties() -> None:
    """Single route works and identical ties preserve original order."""
    single = rank_routes([_route_with_metrics("only", "via I-80", 100.0)])
    assert len(single) == 1
    assert single[0]["rank"] == 1
    assert single[0]["recommended"] is True

    t1 = _route_with_metrics("first", "via A", 100.0)
    t2 = _route_with_metrics("second", "via B", 100.0)
    tied = rank_routes([t1, t2])
    assert [r["id"] for r in tied] == ["first", "second"]


def test_explanation_templates_for_fastest_slower_all_no_travel_and_unknown() -> None:
    """Explanation covers fastest+safest, safer-but-slower, all-no-travel, and missing weather."""
    fastest_safe = rank_routes([
        _route_with_metrics("r1", "via I-80", 100.0, severe=0.0),
        _route_with_metrics("r2", "via I-70", 120.0, severe=10.0),
    ])
    exp1 = build_explanation(fastest_safe)
    assert "fastest" in exp1.lower() and "safest" in exp1.lower()

    safer_slower = rank_routes([
        _route_with_metrics("r1", "via I-80", 100.0, severe=12.0),
        _route_with_metrics("r2", "via I-70", 108.0, severe=0.0),
    ])
    exp2 = build_explanation(safer_slower)
    assert "0" in exp2 and "12" in exp2 and "8 min" in exp2

    all_no_travel = rank_routes([
        _route_with_metrics("r1", "via I-80", 100.0, no_travel=10.0),
        _route_with_metrics("r2", "via I-70", 110.0, no_travel=25.0),
    ])
    exp3 = build_explanation(all_no_travel)
    assert "do not travel on any route at this time" in exp3.lower()

    with_unknown = rank_routes([
        _route_with_metrics("r1", "via I-80", 100.0, unknown=15.0),
    ])
    exp4 = build_explanation(with_unknown)
    assert "weather data missing for 15" in exp4.lower()
