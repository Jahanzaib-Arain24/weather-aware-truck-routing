"""Pure route metrics calculation, ranking, and deterministic explanation builder."""

from typing import Any

LEVEL_ORDER = ("low", "moderate", "high", "severe", "no_travel")


def _fmt_miles(miles: float) -> str:
    """Format miles cleanly without unnecessary trailing .0."""
    rounded = round(miles, 1)
    return f"{int(rounded)}" if rounded.is_integer() else f"{rounded:.1f}"


def compute_route_metrics(
    route: dict[str, Any],
    checkpoints: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate mile-weighted risk metrics for a route from its classified checkpoints."""
    buckets = {lvl: 0.0 for lvl in LEVEL_ORDER}
    unknown_miles = 0.0
    known_miles = 0.0
    weighted_score_sum = 0.0
    worst_idx = -1

    for cp in checkpoints:
        owned = float(cp["owned_miles"])
        risk = cp["risk"]
        level = risk.get("level")
        score = risk.get("score")

        if cp.get("weather_unavailable") or level is None or score is None:
            unknown_miles += owned
            continue

        buckets[level] += owned
        known_miles += owned
        weighted_score_sum += owned * float(score)
        idx = LEVEL_ORDER.index(level)
        if idx > worst_idx:
            worst_idx = idx

    total_miles = known_miles + unknown_miles
    avg_risk = round(weighted_score_sum / known_miles, 2) if known_miles > 0.0 else None
    coverage_pct = round((known_miles / total_miles) * 100.0, 1) if total_miles > 0.0 else 0.0
    worst_level = LEVEL_ORDER[worst_idx] if worst_idx >= 0 else "unknown"

    return {
        "low_miles": round(buckets["low"], 2),
        "moderate_miles": round(buckets["moderate"], 2),
        "high_miles": round(buckets["high"], 2),
        "severe_miles": round(buckets["severe"], 2),
        "no_travel_miles": round(buckets["no_travel"], 2),
        "unknown_miles": round(unknown_miles, 2),
        "weather_coverage_pct": coverage_pct,
        "avg_risk": avg_risk,
        "worst_level": worst_level,
    }


def _sort_key(route: dict[str, Any]) -> tuple[float, float, float, float, float]:
    """Return A7 ascending sort key rounded to 2 decimals for float stability."""
    m = route["metrics"]
    avg_risk = m["avg_risk"] if m["avg_risk"] is not None else 99.0
    return (
        round(float(m["no_travel_miles"]), 2),
        round(float(m["severe_miles"]), 2),
        round(float(m["high_miles"]), 2),
        round(float(avg_risk), 2),
        round(float(route["duration_min"]), 2),
    )


def rank_routes(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort routes by safety-first A7 preference and assign rank + recommended flag."""
    ordered = sorted(routes, key=_sort_key)
    ranked: list[dict[str, Any]] = []
    for idx, route in enumerate(ordered, start=1):
        ranked.append({**route, "rank": idx, "recommended": idx == 1})
    return ranked


def build_explanation(ranked_routes: list[dict[str, Any]]) -> str:
    """Build a deterministic, human-readable recommendation explanation."""
    if not ranked_routes:
        return "No routes available to evaluate."

    best = ranked_routes[0]
    bm = best["metrics"]

    if all(r["metrics"]["no_travel_miles"] > 0 for r in ranked_routes):
        base = (
            f"Do not travel on any route at this time. {best['summary']} has the fewest "
            f"No Travel miles ({_fmt_miles(bm['no_travel_miles'])} mi)."
        )
    else:
        fastest = min(ranked_routes, key=lambda r: r["duration_min"])
        if best["id"] == fastest["id"] or best["duration_min"] <= fastest["duration_min"] + 0.5:
            base = (
                f"{best['summary']} is both the fastest and safest route "
                f"({_fmt_miles(bm['severe_miles'])} severe mi, "
                f"{_fmt_miles(bm['high_miles'])} high mi)."
            )
        else:
            fm = fastest["metrics"]
            extra_min = max(1, int(round(best["duration_min"] - fastest["duration_min"])))
            if fm["severe_miles"] != bm["severe_miles"]:
                base = (
                    f"{best['summary']} has {_fmt_miles(bm['severe_miles'])} severe miles vs "
                    f"{_fmt_miles(fm['severe_miles'])} on {fastest['summary']}, "
                    f"and only {extra_min} min longer."
                )
            elif fm["high_miles"] != bm["high_miles"]:
                base = (
                    f"{best['summary']} has {_fmt_miles(bm['high_miles'])} high-risk miles vs "
                    f"{_fmt_miles(fm['high_miles'])} on {fastest['summary']}, "
                    f"and only {extra_min} min longer."
                )
            else:
                b_avg = bm["avg_risk"] if bm["avg_risk"] is not None else 0.0
                f_avg = fm["avg_risk"] if fm["avg_risk"] is not None else 0.0
                base = (
                    f"{best['summary']} has lower average risk ({b_avg:.2f} vs {f_avg:.2f} "
                    f"on {fastest['summary']}), and only {extra_min} min longer."
                )

    if bm["unknown_miles"] > 0:
        base += f" Weather data missing for {_fmt_miles(bm['unknown_miles'])} miles of this route."

    return base
