"""Unit tests for Open-Meteo weather service (written before implementation)."""

from datetime import datetime, timedelta, timezone
import logging

import pytest
import requests
import responses
from django.core.cache import cache

from trucking.services.sampling import sample_route_checkpoints
from trucking.services.weather import (
    OPEN_METEO_URL,
    attach_weather,
    select_hour_index,
)


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Ensure LocMemCache is clean before each test."""
    cache.clear()


def _hourly_payload(
    start_iso: str = "2026-12-06T12:00",
    hours: int = 10,
    wind: float = 15.0,
    gust: float = 22.0,
    rain: float = 0.0,
    showers: float = 0.0,
    snow: float = 0.0,
    lat: float = 41.88,
    lng: float = -87.63,
) -> dict:
    """Build a realistic Open-Meteo single-location hourly response."""
    start = datetime.fromisoformat(start_iso).replace(tzinfo=timezone.utc)
    times = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)]
    return {
        "latitude": lat,
        "longitude": lng,
        "hourly": {
            "time": times,
            "wind_speed_10m": [wind + i for i in range(hours)],
            "wind_gusts_10m": [gust + i for i in range(hours)],
            "rain": [rain] * hours,
            "showers": [showers] * hours,
            "snowfall": [snow] * hours,
        },
    }


def test_select_hour_index_nearest_tie_break_and_clamping() -> None:
    """select_hour_index rounds half-up, clamps out-of-range ETAs, and flags extrapolation."""
    times = ["2026-12-06T14:00", "2026-12-06T15:00", "2026-12-06T16:00"]

    assert select_hour_index(datetime(2026, 12, 6, 14, 20, tzinfo=timezone.utc), times) == (0, False)
    assert select_hour_index(datetime(2026, 12, 6, 14, 30, tzinfo=timezone.utc), times) == (1, False)
    assert select_hour_index(datetime(2026, 12, 6, 14, 40, tzinfo=timezone.utc), times) == (1, False)

    # Before forecast start -> first hour, not extrapolated
    assert select_hour_index(datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc), times) == (0, False)
    # Beyond forecast horizon -> last hour, extrapolated=True
    assert select_hour_index(datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc), times) == (2, True)


@responses.activate
def test_single_location_object_response_and_rain_plus_showers() -> None:
    """Single coordinate returns dict; rain + showers are summed and gusts returned."""
    responses.add(
        responses.GET,
        OPEN_METEO_URL,
        json=_hourly_payload(
            start_iso="2026-12-06T12:00",
            hours=5,
            wind=20.0,
            gust=31.0,
            rain=0.15,
            showers=0.10,
            snow=0.2,
            lat=41.91,  # shifted by Open-Meteo grid
            lng=-87.60,
        ),
        status=200,
    )

    checkpoints = [
        {
            "mile": 0.0,
            "lat": 41.88,
            "lng": -87.63,
            "eta": datetime(2026, 12, 6, 14, 15, tzinfo=timezone.utc),
            "owned_miles": 10.0,
        }
    ]
    result = attach_weather(checkpoints)
    cp = result[0]
    assert cp["weather_unavailable"] is False
    assert cp["forecast_extrapolated"] is False
    assert cp["forecast_time"] == "2026-12-06T14:00"
    assert cp["weather"]["wind_mph"] == pytest.approx(22.0)  # index 2 -> 20 + 2
    assert cp["weather"]["gust_mph"] == pytest.approx(33.0)
    assert cp["weather"]["rain_in_hr"] == pytest.approx(0.25)  # 0.15 + 0.10
    assert cp["weather"]["snow_in_hr"] == pytest.approx(0.2)


@responses.activate
def test_cache_stores_full_hourly_series_for_different_etas() -> None:
    """Two checkpoints at same location with different ETAs trigger only 1 HTTP call."""
    responses.add(
        responses.GET,
        OPEN_METEO_URL,
        json=_hourly_payload(start_iso="2026-12-06T12:00", hours=6, wind=10.0),
        status=200,
    )

    first = attach_weather([
        {
            "mile": 0.0,
            "lat": 41.88,
            "lng": -87.63,
            "eta": datetime(2026, 12, 6, 13, 0, tzinfo=timezone.utc),
            "owned_miles": 10.0,
        }
    ])
    second = attach_weather([
        {
            "mile": 0.0,
            "lat": 41.88,
            "lng": -87.63,
            "eta": datetime(2026, 12, 6, 16, 0, tzinfo=timezone.utc),
            "owned_miles": 10.0,
        }
    ])

    assert len(responses.calls) == 1
    assert first[0]["weather"]["wind_mph"] == pytest.approx(11.0)
    assert second[0]["weather"]["wind_mph"] == pytest.approx(14.0)


@responses.activate
def test_batching_deduplication_and_parallel_order_mapping() -> None:
    """Over 50 unique locations split into parallel batches and preserve exact order."""
    # 55 unique locations + 5 duplicate locations = 60 checkpoints -> 2 batches (50 + 5)
    checkpoints = []
    for i in range(55):
        checkpoints.append({
            "mile": float(i * 10),
            "lat": 40.0 + i * 0.05,
            "lng": -90.0 - i * 0.05,
            "eta": datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
            "owned_miles": 10.0,
        })
    # Add 5 duplicates of the first 5
    for i in range(5):
        checkpoints.append(dict(checkpoints[i]))

    def batch_callback(request):
        lats = request.params["latitude"].split(",")
        count = len(lats)
        # Return shifted lat/lng so mapping MUST rely on order, not returned coords
        payload = [
            _hourly_payload(
                start_iso="2026-12-06T12:00",
                hours=2,
                wind=float(idx) + float(lats[idx]),
                lat=99.0,
                lng=99.0,
            )
            for idx in range(count)
        ]
        import json as _json
        return (200, {}, _json.dumps(payload if count > 1 else payload[0]))

    responses.add_callback(
        responses.GET,
        OPEN_METEO_URL,
        callback=batch_callback,
        content_type="application/json",
    )

    result = attach_weather(checkpoints)
    assert len(responses.calls) == 2
    assert len(result) == 60
    # Verify exact order mapping for first, 50th, and 54th unique location
    assert result[0]["weather"]["wind_mph"] == pytest.approx(0.0 + 40.0)
    assert result[49]["weather"]["wind_mph"] == pytest.approx(49.0 + (40.0 + 49 * 0.05))
    assert result[54]["weather"]["wind_mph"] == pytest.approx(4.0 + (40.0 + 54 * 0.05))
    assert result[55]["weather"]["wind_mph"] == result[0]["weather"]["wind_mph"]


@responses.activate
def test_negative_null_and_short_arrays_mark_weather_unavailable() -> None:
    """Negative values, null values, or truncated hourly arrays mark checkpoint unavailable."""
    bad_neg = _hourly_payload(hours=3, wind=-5.0)
    bad_null = _hourly_payload(hours=3)
    bad_null["hourly"]["rain"][1] = None
    bad_short = _hourly_payload(hours=3)
    bad_short["hourly"]["snowfall"] = [0.0]  # shorter than time array

    responses.add(
        responses.GET,
        OPEN_METEO_URL,
        json=[bad_neg, bad_null, bad_short],
        status=200,
    )

    eta = datetime(2026, 12, 6, 13, 0, tzinfo=timezone.utc)
    checkpoints = [
        {"mile": 0.0, "lat": 40.0, "lng": -90.0, "eta": eta, "owned_miles": 10.0},
        {"mile": 10.0, "lat": 41.0, "lng": -91.0, "eta": eta, "owned_miles": 10.0},
        {"mile": 20.0, "lat": 42.0, "lng": -92.0, "eta": eta, "owned_miles": 10.0},
    ]

    result = attach_weather(checkpoints)
    assert all(cp["weather_unavailable"] is True for cp in result)
    assert all(cp["weather"] is None for cp in result)


@responses.activate
def test_chunk_failure_only_affects_failed_chunk_and_logs_retry_after(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """If one batch fails (429 with Retry-After), its checkpoints are unavailable while others succeed."""
    checkpoints = [
        {
            "mile": float(i),
            "lat": 40.0 + i * 0.1,
            "lng": -90.0 - i * 0.1,
            "eta": datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
            "owned_miles": 1.0,
        }
        for i in range(55)
    ]

    def partial_fail_callback(request):
        count = len(request.params["latitude"].split(","))
        if count == 5:
            return (429, {"Retry-After": "30"}, '{"error": true}')
        import json as _json
        return (200, {}, _json.dumps([_hourly_payload(hours=2, wind=12.0) for _ in range(count)]))

    responses.add_callback(
        responses.GET,
        OPEN_METEO_URL,
        callback=partial_fail_callback,
        content_type="application/json",
    )

    with caplog.at_level(logging.WARNING):
        result = attach_weather(checkpoints)

    # Depending on batch ordering, 50 succeed and 5 are unavailable
    ok_count = sum(1 for cp in result if not cp["weather_unavailable"])
    fail_count = sum(1 for cp in result if cp["weather_unavailable"])
    assert ok_count == 50
    assert fail_count == 5
    assert "Retry-After=30" in caplog.text


@responses.activate
def test_integration_with_sampling_output() -> None:
    """attach_weather integrates seamlessly with sample_route_checkpoints output."""
    route = {
        "id": "route-1",
        "summary": "I-80",
        "distance_mi": 50.0,
        "duration_min": 60.0,
        "coordinates": [[-90.0, 40.0], [-89.0, 40.0]],
        "cumulative_miles": [0.0, 50.0],
        "cumulative_seconds": [0.0, 3600.0],
    }
    dep = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    checkpoints = sample_route_checkpoints(route, dep, 25)

    responses.add(
        responses.GET,
        OPEN_METEO_URL,
        json=[_hourly_payload(start_iso="2026-12-06T12:00", hours=4, wind=18.0) for _ in range(3)],
        status=200,
    )

    enriched = attach_weather(checkpoints)
    assert len(enriched) == 3
    assert [cp["mile"] for cp in enriched] == [0.0, 25.0, 50.0]
    assert enriched[0]["weather"]["wind_mph"] == pytest.approx(18.0)
    assert enriched[2]["weather"]["wind_mph"] == pytest.approx(19.0)  # 13:00 UTC -> index 1


@responses.activate
def test_weather_cache_refetches_when_cached_series_too_short_for_eta() -> None:
    """Cached 2-day series is re-fetched when a later request needs a 4-day ETA."""
    today_midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    short_payload = _hourly_payload(start_iso=today_midnight.strftime("%Y-%m-%dT%H:%M"), hours=48, wind=12.0)
    long_payload = _hourly_payload(start_iso=today_midnight.strftime("%Y-%m-%dT%H:%M"), hours=120, wind=20.0)

    responses.add(responses.GET, OPEN_METEO_URL, json=short_payload, status=200)
    responses.add(responses.GET, OPEN_METEO_URL, json=long_payload, status=200)

    cp_day1 = [{
        "mile": 0.0,
        "lat": 41.88,
        "lng": -87.63,
        "eta": today_midnight + timedelta(hours=20),
        "owned_miles": 10.0,
    }]
    res1 = attach_weather(cp_day1, forecast_days=2)
    assert res1[0]["forecast_extrapolated"] is False

    cp_day4 = [{
        "mile": 0.0,
        "lat": 41.88,
        "lng": -87.63,
        "eta": today_midnight + timedelta(hours=90),
        "owned_miles": 10.0,
    }]
    res2 = attach_weather(cp_day4, forecast_days=5)

    assert len(responses.calls) == 2
    assert res2[0]["forecast_extrapolated"] is False
    assert res2[0]["weather"]["wind_mph"] == pytest.approx(20.0 + 90)
