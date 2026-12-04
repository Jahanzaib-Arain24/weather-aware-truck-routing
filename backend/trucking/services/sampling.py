"""Pure checkpoint sampling, owned-miles, and ETA calculation."""

from datetime import datetime, timedelta, timezone
from typing import Any

from trucking.services.geo import interpolate_point_at_mile

DESTINATION_EPSILON_MILES = 0.01


def _build_target_miles(total_miles: float, interval_miles: int) -> list[float]:
    """Build checkpoint mile markers at 0, interval, 2*interval, ..., and total_miles."""
    miles: list[float] = [0.0]
    current = float(interval_miles)
    while current < total_miles - DESTINATION_EPSILON_MILES:
        miles.append(current)
        current += interval_miles

    if total_miles > DESTINATION_EPSILON_MILES:
        miles.append(total_miles)

    return miles


def sample_route_checkpoints(
    route: dict[str, Any],
    departure_utc: datetime,
    interval_miles: int,
) -> list[dict[str, Any]]:
    """Sample weather checkpoints along a route with ETA and owned miles."""
    if departure_utc.tzinfo is None or departure_utc.utcoffset() is None:
        raise ValueError("departure_utc must be timezone-aware")
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive")

    dep_utc = departure_utc.astimezone(timezone.utc)
    coordinates: list[list[float]] = route["coordinates"]
    cum_miles: list[float] = route["cumulative_miles"]
    cum_seconds: list[float] = route["cumulative_seconds"]

    total_miles = float(cum_miles[-1])
    target_miles = _build_target_miles(total_miles, interval_miles)

    checkpoints: list[dict[str, Any]] = []
    count = len(target_miles)

    for idx, mile in enumerate(target_miles):
        lat, lng, seconds = interpolate_point_at_mile(
            coordinates,
            cum_miles,
            cum_seconds,
            mile,
        )
        left = 0.0 if idx == 0 else (target_miles[idx - 1] + mile) / 2.0
        right = total_miles if idx == count - 1 else (mile + target_miles[idx + 1]) / 2.0
        owned_miles = max(0.0, right - left)

        checkpoints.append(
            {
                "mile": round(mile, 6) if mile != total_miles else total_miles,
                "lat": lat,
                "lng": lng,
                "eta": dep_utc + timedelta(seconds=seconds),
                "owned_miles": owned_miles,
            }
        )

    return checkpoints
