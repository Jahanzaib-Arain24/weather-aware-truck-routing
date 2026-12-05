"""Pipeline orchestrator for weather-aware truck route analysis."""

from datetime import datetime, timedelta, timezone
import math
import time
from typing import Any

from trucking.services.geo import simplify_polyline
from trucking.services.recommend import (
    build_explanation,
    compute_route_metrics,
    rank_routes,
)
from trucking.services.risk import classify
from trucking.services.routing import get_routes_with_provider
from trucking.services.sampling import sample_route_checkpoints
from trucking.services.weather import attach_weather


def analyze_trip(
    origin: dict[str, Any],
    destination: dict[str, Any],
    departure_dt: datetime,
    load_lb: float,
    interval_miles: int = 25,
) -> dict[str, Any]:
    """Run routing, sampling, batched weather, risk classification, and ranking."""
    t_total_start = time.perf_counter()
    departure_utc = departure_dt.astimezone(timezone.utc)

    t0 = time.perf_counter()
    routing_result = get_routes_with_provider(origin, destination)
    routing_ms = (time.perf_counter() - t0) * 1000.0

    raw_routes = routing_result["routes"]
    warnings: list[str] = list(routing_result.get("warnings", []))

    t1 = time.perf_counter()
    sampled_per_route: list[list[dict[str, Any]]] = []
    all_checkpoints: list[dict[str, Any]] = []
    slices: list[tuple[int, int]] = []
    for route in raw_routes:
        cps = sample_route_checkpoints(route, departure_utc, interval_miles)
        start_idx = len(all_checkpoints)
        all_checkpoints.extend(cps)
        slices.append((start_idx, len(all_checkpoints)))
        sampled_per_route.append(cps)
    sampling_ms = (time.perf_counter() - t1) * 1000.0

    max_dur_min = max((float(r["duration_min"]) for r in raw_routes), default=0.0)
    today_midnight_utc = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end_utc = departure_utc + timedelta(minutes=max_dur_min)
    hours_from_midnight = max(0.0, (end_utc - today_midnight_utc).total_seconds() / 3600.0)
    forecast_days = max(2, min(7, math.ceil(hours_from_midnight / 24.0)))

    t2 = time.perf_counter()
    enriched_all = attach_weather(all_checkpoints, forecast_days=forecast_days)
    weather_ms = (time.perf_counter() - t2) * 1000.0

    t3 = time.perf_counter()
    unavailable_count = 0
    extrapolated_count = 0
    weather_warnings: list[str] = []
    evaluated_routes: list[dict[str, Any]] = []

    for route, (start_idx, end_idx) in zip(raw_routes, slices):
        route_cps_raw = enriched_all[start_idx:end_idx]
        classified_cps: list[dict[str, Any]] = []

        for cp in route_cps_raw:
            if cp["forecast_extrapolated"]:
                extrapolated_count += 1
            if cp["weather_unavailable"] or cp["weather"] is None:
                unavailable_count += 1
                err_msg = cp.get("weather_error")
                if err_msg and err_msg not in weather_warnings:
                    weather_warnings.append(err_msg)
                risk_obj = {
                    "level": None,
                    "score": None,
                    "reason": "Weather data unavailable",
                }
            else:
                w = cp["weather"]
                risk_full = classify(
                    wind_mph=w["wind_mph"],
                    rain_in_hr=w["rain_in_hr"],
                    snow_in_hr=w["snow_in_hr"],
                    load_lb=load_lb,
                )
                risk_obj = {
                    "level": risk_full["level"],
                    "score": risk_full["score"],
                    "reason": risk_full["reason"],
                }

            classified_cps.append(
                {
                    "mile": round(float(cp["mile"]), 2),
                    "lat": round(float(cp["lat"]), 5),
                    "lng": round(float(cp["lng"]), 5),
                    "eta": cp["eta"].astimezone(timezone.utc).isoformat(),
                    "owned_miles": round(float(cp["owned_miles"]), 2),
                    "weather": cp["weather"],
                    "risk": risk_obj,
                    "forecast_extrapolated": cp["forecast_extrapolated"],
                    "weather_unavailable": cp["weather_unavailable"],
                }
            )

        metrics = compute_route_metrics(route, classified_cps)
        arrival_utc = departure_utc + timedelta(minutes=float(route["duration_min"]))
        simplified_coords = simplify_polyline(route["coordinates"], max_points=1500)

        evaluated_routes.append(
            {
                "id": route["id"],
                "summary": route["summary"],
                "source": route.get("source", "provider_alternative"),
                "eta_method": route.get("eta_method", "annotations"),
                "distance_mi": route["distance_mi"],
                "duration_min": route["duration_min"],
                "arrival_time": arrival_utc.isoformat(),
                "geometry": {
                    "type": "LineString",
                    "coordinates": simplified_coords,
                },
                "metrics": metrics,
                "checkpoints": classified_cps,
            }
        )

    ranked_routes = rank_routes(evaluated_routes)
    explanation = build_explanation(ranked_routes)
    classify_ms = (time.perf_counter() - t3) * 1000.0

    if unavailable_count > 0:
        for w_msg in weather_warnings:
            if w_msg not in warnings:
                warnings.append(w_msg)
        warnings.append(
            f"Weather data was unavailable for {unavailable_count} checkpoint(s); "
            "those segments are marked unknown and excluded from average risk."
        )
    if extrapolated_count > 0:
        warnings.append(
            f"ETA exceeded the 7-day forecast horizon for {extrapolated_count} checkpoint(s); "
            "the last available forecast hour was used."
        )
    if ranked_routes and all(r["metrics"]["no_travel_miles"] > 0 for r in ranked_routes):
        warnings.append("Do not travel on any route at this time.")

    total_ms = (time.perf_counter() - t_total_start) * 1000.0

    return {
        "provider": routing_result["provider"],
        "routes_returned": routing_result["routes_returned"],
        "recommended_route_id": ranked_routes[0]["id"] if ranked_routes else None,
        "explanation": explanation,
        "warnings": warnings,
        "routes": ranked_routes,
        "meta": {
            "wasted_via_calls": routing_result.get("wasted_via_calls", 0),
            "timings_ms": {
                "routing": round(routing_ms, 1),
                "sampling": round(sampling_ms, 1),
                "weather": round(weather_ms, 1),
                "classify": round(classify_ms, 1),
                "total": round(total_ms, 1),
            },
        },
    }
