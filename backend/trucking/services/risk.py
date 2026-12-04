"""Pure weather and load risk classification engine for truck routing."""

from typing import Any

LEVELS: list[str] = ["low", "moderate", "high", "severe", "no_travel"]

LEVEL_LABELS: dict[str, str] = {
    "low": "Low",
    "moderate": "Moderate",
    "high": "High",
    "severe": "Severe",
    "no_travel": "No Travel",
}


def _fmt_num(value: float) -> str:
    """Format a number cleanly without trailing .0 for whole numbers."""
    return f"{value:g}"


def _max_level(*levels: str) -> str:
    """Return the highest-severity risk level from the given levels."""
    return max(levels, key=LEVELS.index)


def wind_level(mph: float) -> str:
    """Classify sustained wind speed (mph) into a risk level."""
    if mph < 25:
        return "low"
    if mph < 35:
        return "moderate"
    if mph < 45:
        return "high"
    if mph < 55:
        return "severe"
    return "no_travel"


def rain_level(in_hr: float) -> str:
    """Classify rainfall rate (in/hr) into a risk level."""
    if in_hr < 0.10:
        return "low"
    if in_hr < 0.25:
        return "moderate"
    if in_hr < 0.50:
        return "high"
    if in_hr <= 1.00:
        return "severe"
    return "no_travel"


def snow_level(in_hr: float) -> str:
    """Classify snowfall rate (in/hr) into a risk level."""
    if in_hr < 0.5:
        return "low"
    if in_hr < 1.0:
        return "moderate"
    if in_hr < 2.0:
        return "high"
    if in_hr <= 3.0:
        return "severe"
    return "no_travel"


def classify(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_lb: float,
) -> dict[str, Any]:
    """Classify checkpoint weather and load weight into a combined risk result."""
    base_wind = wind_level(wind_mph)
    rain_lvl = rain_level(rain_in_hr)
    snow_lvl = snow_level(snow_in_hr)

    wind_final = base_wind
    load_rule_applied: str | None = None

    if 45 <= wind_mph < 55 and load_lb > 30_000:
        wind_final = _max_level(base_wind, "no_travel")
        load_rule_applied = (
            f"Wind {_fmt_num(wind_mph)} mph with {load_lb:,.0f} lb load → "
            f"No Travel (45–54 mph and load >30,000 lb)"
        )
    elif 35 <= wind_mph < 45 and load_lb > 40_000:
        wind_final = _max_level(base_wind, "severe")
        load_rule_applied = (
            f"Wind {_fmt_num(wind_mph)} mph with {load_lb:,.0f} lb load → "
            f"Severe (35–44 mph and load >40,000 lb)"
        )

    final_level = _max_level(wind_final, rain_lvl, snow_lvl)

    wind_reason = (
        load_rule_applied
        if load_rule_applied is not None
        else f"Wind {_fmt_num(wind_mph)} mph → {LEVEL_LABELS[wind_final]}"
    )
    rain_reason = f"Rain {_fmt_num(rain_in_hr)} in/hr → {LEVEL_LABELS[rain_lvl]}"
    snow_reason = f"Snow {_fmt_num(snow_in_hr)} in/hr → {LEVEL_LABELS[snow_lvl]}"

    drivers = [
        {"condition": "wind", "level": wind_final, "reason": wind_reason},
        {"condition": "rain", "level": rain_lvl, "reason": rain_reason},
        {"condition": "snow", "level": snow_lvl, "reason": snow_reason},
    ]

    top_reasons = [d["reason"] for d in drivers if d["level"] == final_level]
    summary_reason = (
        "All weather conditions are low risk"
        if final_level == "low"
        else "; ".join(top_reasons)
    )

    return {
        "level": final_level,
        "score": LEVELS.index(final_level) + 1,
        "reason": summary_reason,
        "drivers": drivers,
        "load_rule_applied": load_rule_applied,
    }
