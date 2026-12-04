"""Unit tests for the pure risk classification engine (written before implementation)."""

import pytest

from trucking.services.risk import LEVELS, classify


@pytest.mark.parametrize(
    ("wind_mph", "expected_level"),
    [
        (24.9, "low"),
        (25, "moderate"),
        (34.9, "moderate"),
        (35, "high"),
        (44.9, "high"),
        (45, "severe"),
        (54.9, "severe"),
        (55, "no_travel"),
        (55.0, "no_travel"),
    ],
)
def test_wind_only_thresholds(wind_mph: float, expected_level: str) -> None:
    """Wind thresholds classify accurately at every boundary for a 20,000 lb load."""
    result = classify(wind_mph=wind_mph, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=20_000)
    assert result["level"] == expected_level
    assert result["score"] == LEVELS.index(expected_level) + 1


@pytest.mark.parametrize(
    ("rain_in_hr", "expected_level"),
    [
        (0.099, "low"),
        (0.10, "moderate"),
        (0.249, "moderate"),
        (0.25, "high"),
        (0.50, "severe"),
        (1.00, "severe"),
        (1.01, "no_travel"),
    ],
)
def test_rain_only_thresholds(rain_in_hr: float, expected_level: str) -> None:
    """Rain thresholds classify accurately at every boundary."""
    result = classify(wind_mph=0.0, rain_in_hr=rain_in_hr, snow_in_hr=0.0, load_lb=20_000)
    assert result["level"] == expected_level
    assert result["score"] == LEVELS.index(expected_level) + 1


@pytest.mark.parametrize(
    ("snow_in_hr", "expected_level"),
    [
        (0.49, "low"),
        (0.5, "moderate"),
        (1.0, "high"),
        (2.0, "severe"),
        (3.0, "severe"),
        (3.01, "no_travel"),
    ],
)
def test_snow_only_thresholds(snow_in_hr: float, expected_level: str) -> None:
    """Snow thresholds classify accurately at every boundary."""
    result = classify(wind_mph=0.0, rain_in_hr=0.0, snow_in_hr=snow_in_hr, load_lb=20_000)
    assert result["level"] == expected_level
    assert result["score"] == LEVELS.index(expected_level) + 1


@pytest.mark.parametrize(
    ("wind_mph", "load_lb", "expected_level", "expect_load_rule"),
    [
        (50, 30_001, "no_travel", True),
        (50, 30_000, "severe", False),
        (45, 30_000, "severe", False),
        (45, 30_001, "no_travel", True),
        (40, 40_001, "severe", True),
        (40, 40_000, "high", False),
        (35, 40_001, "severe", True),
        (34.9, 80_000, "moderate", False),
        (55, 0, "no_travel", False),
        (55, 80_000, "no_travel", False),
        (30, 80_000, "moderate", False),
    ],
)
def test_load_rules(
    wind_mph: float,
    load_lb: float,
    expected_level: str,
    expect_load_rule: bool,
) -> None:
    """Load rules raise wind risk only at the exact weight and wind boundaries."""
    result = classify(wind_mph=wind_mph, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=load_lb)
    assert result["level"] == expected_level
    assert result["score"] == LEVELS.index(expected_level) + 1
    if expect_load_rule:
        assert result["load_rule_applied"] is not None
        assert len(result["load_rule_applied"]) > 0
    else:
        assert result["load_rule_applied"] is None


@pytest.mark.parametrize(
    ("wind_mph", "rain_in_hr", "snow_in_hr", "load_lb", "expected_level"),
    [
        (20, 0.6, 0.0, 20_000, "severe"),
        (40, 0.3, 0.0, 45_000, "severe"),
        (40, 0.6, 0.0, 45_000, "severe"),
        (0, 0.0, 0.0, 0, "low"),
        (20, 1.2, 0.0, 10_000, "no_travel"),
    ],
)
def test_combined_conditions(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_lb: float,
    expected_level: str,
) -> None:
    """Combined weather uses worst level after load rules and never lowers risk."""
    result = classify(
        wind_mph=wind_mph,
        rain_in_hr=rain_in_hr,
        snow_in_hr=snow_in_hr,
        load_lb=load_lb,
    )
    assert result["level"] == expected_level
    assert result["score"] == LEVELS.index(expected_level) + 1


def test_reason_and_drivers_are_human_readable() -> None:
    """Drivers and load_rule_applied contain clear, human-readable explanations."""
    result = classify(wind_mph=50, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=35_000)
    assert result["level"] == "no_travel"
    assert result["load_rule_applied"] is not None
    assert "50" in result["load_rule_applied"]
    assert "35,000" in result["load_rule_applied"]
    assert "No Travel" in result["load_rule_applied"]

    assert len(result["drivers"]) == 3
    conditions = {d["condition"]: d for d in result["drivers"]}
    assert set(conditions.keys()) == {"wind", "rain", "snow"}
    assert "50" in conditions["wind"]["reason"]
    assert conditions["wind"]["level"] == "no_travel"
    assert conditions["rain"]["level"] == "low"
    assert conditions["snow"]["level"] == "low"
