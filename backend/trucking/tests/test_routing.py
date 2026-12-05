"""Unit tests for routing providers using mocked HTTP responses."""

from concurrent.futures import ThreadPoolExecutor
import logging

import pytest
import requests
import responses
from django.core.cache import cache

import trucking.services.routing as routing_mod
from trucking.services.routing import (
    MAPBOX_DIRECTIONS_URL,
    OSRM_DIRECTIONS_URL,
    MapboxProvider,
    OsrmProvider,
    RoutingError,
    get_routes_with_provider,
)

ORIGIN = {"lat": 41.8781, "lng": -87.6298}
DEST = {"lat": 39.7392, "lng": -104.9903}


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Ensure LocMemCache is clean before each test."""
    cache.clear()


@pytest.fixture(autouse=True)
def track_routing_executors(monkeypatch: pytest.MonkeyPatch):
    """Track ThreadPoolExecutors created in routing.py and join them on teardown."""
    executors: list[ThreadPoolExecutor] = []
    real_executor = ThreadPoolExecutor

    def _tracked_executor(*args, **kwargs) -> ThreadPoolExecutor:
        ex = real_executor(*args, **kwargs)
        executors.append(ex)
        return ex

    monkeypatch.setattr(routing_mod, "ThreadPoolExecutor", _tracked_executor)
    yield executors
    for ex in executors:
        ex.shutdown(wait=True)


def _drain_executors(executors: list[ThreadPoolExecutor]) -> None:
    """Wait for all tracked routing executors to finish in-flight threads."""
    for ex in executors:
        ex.shutdown(wait=True)


def _mapbox_route(
    distance_m: float,
    duration_s: float,
    summary: str = "I-80 W",
    with_annotations: bool = True,
) -> dict:
    """Build a realistic Mapbox Directions v5 route object."""
    coords = [[-87.6298, 41.8781], [-96.0, 41.2], [-104.9903, 39.7392]]
    route = {
        "distance": distance_m,
        "duration": duration_s,
        "geometry": {"type": "LineString", "coordinates": coords},
        "legs": [{"summary": summary}],
    }
    if with_annotations:
        route["legs"][0]["annotation"] = {
            "distance": [distance_m * 0.4, distance_m * 0.6],
            "duration": [duration_s * 0.4, duration_s * 0.6],
        }
    return route


@responses.activate
def test_mapbox_parses_three_routes_sorted_by_fastest() -> None:
    """MapboxProvider normalizes up to 3 routes and orders fastest as route-1."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _mapbox_route(1_609_344.0, 54000.0, "I-70 W"),  # 1000 mi, 900 min
                _mapbox_route(1_609_344.0, 50400.0, "I-80 W"),  # 1000 mi, 840 min (fastest)
                _mapbox_route(1_770_278.4, 57600.0, "I-90 W"),  # 1100 mi, 960 min
            ],
        },
        status=200,
    )

    provider = MapboxProvider(token="pk.test-secret-token")
    routes = provider.get_routes(ORIGIN, DEST)

    assert len(routes) == 3
    assert [r["id"] for r in routes] == ["route-1", "route-2", "route-3"]
    assert routes[0]["summary"] == "via I-80 W"
    assert routes[0]["duration_min"] == pytest.approx(840.0)
    assert routes[0]["distance_mi"] == pytest.approx(1000.0)
    assert routes[0]["provider"] == "mapbox"
    assert len(routes[0]["coordinates"]) == len(routes[0]["cumulative_miles"]) == len(routes[0]["cumulative_seconds"])
    assert routes[0]["cumulative_miles"][0] == 0.0
    assert routes[0]["cumulative_seconds"][0] == 0.0


@responses.activate
def test_single_route_returned_works() -> None:
    """Provider returning only 1 route returns 1 normalized route cleanly."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={"code": "Ok", "routes": [_mapbox_route(160_934.4, 5400.0, "I-55 S")]},
        status=200,
    )

    result = get_routes_with_provider(ORIGIN, DEST, mapbox_token="pk.test-token")
    assert result["provider"] == "mapbox"
    assert len(result["routes"]) == 1
    assert result["routes"][0]["id"] == "route-1"


@responses.activate
def test_empty_summary_uses_route_number_fallback() -> None:
    """Empty legs[].summary falls back to 'Route 1', 'Route 2', etc."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _mapbox_route(160_934.4, 5400.0, ""),
                _mapbox_route(170_000.0, 6000.0, "   "),
            ],
        },
        status=200,
    )

    routes = MapboxProvider(token="pk.test-token").get_routes(ORIGIN, DEST)
    assert routes[0]["summary"] == "Route 1"
    assert routes[1]["summary"] == "Route 2"


@responses.activate
def test_missing_annotations_falls_back_proportionally() -> None:
    """When annotations are absent, duration is distributed proportionally to distance."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [_mapbox_route(1_609_344.0, 36000.0, "I-80 W", with_annotations=False)],
        },
        status=200,
    )

    routes = MapboxProvider(token="pk.test-token").get_routes(ORIGIN, DEST)
    r = routes[0]
    assert len(r["cumulative_miles"]) == len(r["coordinates"])
    assert len(r["cumulative_seconds"]) == len(r["coordinates"])
    assert r["cumulative_miles"][0] == 0.0
    assert r["cumulative_seconds"][0] == 0.0
    assert r["cumulative_seconds"][-1] == pytest.approx(36000.0)
    assert r["cumulative_miles"][1] > 0.0
    assert r["cumulative_miles"][2] > r["cumulative_miles"][1]


@responses.activate
def test_routing_cache_hit_avoids_second_http_call(track_routing_executors: list[ThreadPoolExecutor]) -> None:
    """Second request for same rounded coordinates uses cache and makes no HTTP call."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _mapbox_route(160_934.4, 5400.0, "I-80 W"),
                _mapbox_route(170_000.0, 5600.0, "I-70 W"),
                _mapbox_route(180_000.0, 5800.0, "I-90 W"),
            ],
        },
        status=200,
    )

    first = get_routes_with_provider(ORIGIN, DEST, mapbox_token="pk.test-token")
    _drain_executors(track_routing_executors)
    calls_after_first = len(responses.calls)

    second = get_routes_with_provider(
        {"lat": 41.87814, "lng": -87.62984},
        {"lat": 39.73924, "lng": -104.99034},
        mapbox_token="pk.test-token",
    )

    assert len(responses.calls) == calls_after_first
    assert first["routes"] == second["routes"]


@responses.activate
def test_401_invalid_token_does_not_leak_token(caplog: pytest.LogCaptureFixture) -> None:
    """401 error raises RoutingError and never exposes the Mapbox token in message or logs."""
    secret = "pk.super-secret-do-not-leak-123"
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={"message": "Not Authorized - Invalid Token"},
        status=401,
    )

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(RoutingError) as exc_info:
            MapboxProvider(token=secret).get_routes(ORIGIN, DEST)

    assert len(responses.calls) == 1  # no retry on 4xx
    assert secret not in str(exc_info.value)
    assert secret not in caplog.text


@responses.activate
def test_timeout_raises_routing_error() -> None:
    """Request timeout raises RoutingError with clear timeout message."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        body=requests.Timeout("timed out"),
    )

    with pytest.raises(RoutingError, match="timed out"):
        MapboxProvider(token="pk.test-token").get_routes(ORIGIN, DEST)


@responses.activate
def test_429_rate_limit_raises_without_retry() -> None:
    """429 rate limit raises RoutingError immediately without retrying."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={"message": "Too Many Requests"},
        status=429,
    )

    with pytest.raises(RoutingError, match="rate limit"):
        MapboxProvider(token="pk.test-token").get_routes(ORIGIN, DEST)

    assert len(responses.calls) == 1


@responses.activate
def test_5xx_retries_once_then_succeeds() -> None:
    """5xx server error retries once and succeeds if the retry returns 200."""
    url = f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392"
    responses.add(responses.GET, url, json={"message": "Bad Gateway"}, status=502)
    responses.add(
        responses.GET,
        url,
        json={"code": "Ok", "routes": [_mapbox_route(160_934.4, 5400.0, "I-80 W")]},
        status=200,
    )

    routes = MapboxProvider(token="pk.test-token").get_routes(ORIGIN, DEST)
    assert len(responses.calls) == 2
    assert len(routes) == 1


@responses.activate
def test_no_route_response_raises_routing_error() -> None:
    """NoRoute code or empty routes list raises RoutingError."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={"code": "NoRoute", "routes": []},
        status=200,
    )

    with pytest.raises(RoutingError, match="No route"):
        MapboxProvider(token="pk.test-token").get_routes(ORIGIN, DEST)


@responses.activate
def test_missing_mapbox_token_falls_back_to_osrm_with_warning() -> None:
    """Missing MAPBOX_TOKEN falls back to OSRM and returns a best-effort warning."""
    responses.add(
        responses.GET,
        f"{OSRM_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _mapbox_route(1_609_344.0, 50400.0, "I-80 W"),
                _mapbox_route(1_700_000.0, 55000.0, "I-70 W"),
            ],
        },
        status=200,
    )

    result = get_routes_with_provider(ORIGIN, DEST, mapbox_token="")
    assert result["provider"] == "osrm"
    assert len(result["routes"]) == 2
    assert result["routes"][0]["provider"] == "osrm"
    assert any("best-effort" in w.lower() for w in result["warnings"])


def _long_route(
    coords: list[list[float]],
    distance_mi: float,
    duration_min: float,
    summary: str = "I-80 W",
) -> dict:
    """Build a Mapbox route payload with explicit coordinates."""
    dist_m = distance_mi * 1609.344
    dur_s = duration_min * 60.0
    return {
        "distance": dist_m,
        "duration": dur_s,
        "geometry": {"type": "LineString", "coordinates": coords},
        "legs": [{"summary": summary}],
    }


@responses.activate
def test_provider_three_routes_makes_no_extra_via_calls(track_routing_executors: list[ThreadPoolExecutor]) -> None:
    """When provider already returns 3 routes, Wave 1 via routes are not used and wasted_via_calls is 3."""
    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _mapbox_route(1_609_344.0, 50400.0, "I-80 W"),
                _mapbox_route(1_650_000.0, 52000.0, "I-70 W"),
                _mapbox_route(1_700_000.0, 54000.0, "I-90 W"),
            ],
        },
        status=200,
    )

    result = get_routes_with_provider(ORIGIN, DEST, mapbox_token="pk.test-token")
    _drain_executors(track_routing_executors)
    assert len(result["routes"]) == 3
    assert result["routes_returned"] == 3
    assert all(r["source"] == "provider_alternative" for r in result["routes"])
    assert result["wasted_via_calls"] == 3


@responses.activate
def test_two_routes_generates_third_via_route_and_rejects_bad_candidates() -> None:
    """When provider returns 2 routes, via-candidates are fetched in parallel, filtered, and 3rd added."""
    base_coords = [[-87.6298, 41.8781], [-96.0, 41.5], [-104.9903, 39.7392]]
    alt_coords = [[-87.6298, 41.8781], [-96.0, 39.0], [-104.9903, 39.7392]]
    good_via_coords = [[-87.6298, 41.8781], [-96.0, 43.2], [-104.9903, 39.7392]]
    too_long_coords = [[-87.6298, 41.8781], [-96.0, 44.5], [-104.9903, 39.7392]]
    backtrack_coords = [[-87.6298, 41.8781], [-92.0, 41.0], [-86.0, 41.0], [-104.9903, 39.7392]]

    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _long_route(base_coords, 1000.0, 900.0, "I-80 W"),
                _long_route(alt_coords, 1100.0, 1000.0, "I-70 W"),
            ],
        },
        status=200,
    )

    # 6 parallel via calls:
    # 1: overlaps >80% with base_coords -> reject
    # 2: distance > 1.35x (1400 mi) -> reject
    # 3: backtracking loop -> reject
    # 4: snaps fail (422) -> silently skip
    # 5: valid good_via_coords (1080 mi, 960 min) -> accept!
    # 6: valid but slightly longer (1150 mi, 1020 min) -> available
    via_payloads = [
        (200, {"code": "Ok", "routes": [_long_route(base_coords, 1010.0, 910.0, "I-80 Bus")]}),
        (200, {"code": "Ok", "routes": [_long_route(too_long_coords, 1400.0, 1200.0, "US-20")]}),
        (200, {"code": "Ok", "routes": [_long_route(backtrack_coords, 1100.0, 980.0, "Loop")]}),
        (422, {"code": "InvalidInput"}),
        (200, {"code": "Ok", "routes": [_long_route(good_via_coords, 1080.0, 960.0, "I-90 W")]}),
        (200, {"code": "Ok", "routes": [_long_route(good_via_coords, 1150.0, 1020.0, "I-94 W")]}),
    ]
    call_idx = {"i": 0}

    def via_callback(request):
        idx = min(call_idx["i"], len(via_payloads) - 1)
        call_idx["i"] += 1
        status, body = via_payloads[idx]
        import json as _json
        return (status, {}, _json.dumps(body))

    import re as _re
    responses.add_callback(
        responses.GET,
        _re.compile(r"^https://api\.mapbox\.com/directions/v5/mapbox/driving/[^;]+;[^;]+;[^?]+"),
        callback=via_callback,
        content_type="application/json",
    )

    result = get_routes_with_provider(ORIGIN, DEST, mapbox_token="pk.test-token")
    assert result["routes_returned"] == 3
    assert len(result["routes"]) == 3
    assert [r["id"] for r in result["routes"]] == ["route-1", "route-2", "route-3"]
    # Fastest (900 min) is route-1, 960 min via-route is route-2, 1000 min alt is route-3
    assert result["routes"][0]["source"] == "provider_alternative"
    assert result["routes"][1]["source"] == "generated_via"
    assert result["routes"][1]["summary"] == "via I-90 W"
    assert result["routes"][2]["source"] == "provider_alternative"


@responses.activate
def test_all_via_candidates_fail_returns_two_routes_with_warning() -> None:
    """If all 6 via candidates fail or are rejected, return 2 routes with a warning."""
    base_coords = [[-87.6298, 41.8781], [-96.0, 41.5], [-104.9903, 39.7392]]
    alt_coords = [[-87.6298, 41.8781], [-96.0, 39.0], [-104.9903, 39.7392]]

    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _long_route(base_coords, 1000.0, 900.0, "I-80 W"),
                _long_route(alt_coords, 1100.0, 1000.0, "I-70 W"),
            ],
        },
        status=200,
    )

    import re as _re
    responses.add(
        responses.GET,
        _re.compile(r"^https://api\.mapbox\.com/directions/v5/mapbox/driving/[^;]+;[^;]+;[^?]+"),
        json={"code": "NoRoute", "routes": []},
        status=200,
    )

    result = get_routes_with_provider(ORIGIN, DEST, mapbox_token="pk.test-token")
    assert result["routes_returned"] == 2
    assert len(result["routes"]) == 2
    assert any("2 route" in w.lower() or "fewer than 3" in w.lower() for w in result["warnings"])


def test_ensure_three_routes_early_exit_skips_slow_candidate_and_picks_shortest() -> None:
    """Early exit returns quickly without waiting for slow threads and picks shortest valid route."""
    import time as _time
    from trucking.services.routing import ensure_three_routes

    base_coords = [[-87.6298, 41.8781], [-96.0, 41.5], [-104.9903, 39.7392]]
    alt_coords = [[-87.6298, 41.8781], [-96.0, 39.0], [-104.9903, 39.7392]]
    via_short_coords = [[-87.6298, 41.8781], [-96.0, 43.2], [-104.9903, 39.7392]]
    via_med_coords = [[-87.6298, 41.8781], [-96.0, 43.5], [-104.9903, 39.7392]]

    initial = [
        {
            "id": "route-1",
            "summary": "via I-80 W",
            "distance_mi": 1000.0,
            "duration_min": 900.0,
            "coordinates": base_coords,
            "cumulative_miles": [0.0, 500.0, 1000.0],
            "cumulative_seconds": [0.0, 27000.0, 54000.0],
            "provider": "mapbox",
            "source": "provider_alternative",
            "eta_method": "annotations",
        },
        {
            "id": "route-2",
            "summary": "via I-70 W",
            "distance_mi": 1100.0,
            "duration_min": 1000.0,
            "coordinates": alt_coords,
            "cumulative_miles": [0.0, 550.0, 1100.0],
            "cumulative_seconds": [0.0, 30000.0, 60000.0],
            "provider": "mapbox",
            "source": "provider_alternative",
            "eta_method": "annotations",
        },
    ]

    class FakeSlowProvider:
        name = "mapbox"

        def __init__(self) -> None:
            import threading
            self._lock = threading.Lock()
            self._idx = 0

        def get_route_via(self, origin, via, destination):
            with self._lock:
                self._idx += 1
                call_num = self._idx
            if call_num == 1:
                _time.sleep(0.02)
                return {
                    "id": "cand-med",
                    "summary": "via I-94",
                    "distance_mi": 1120.0,
                    "duration_min": 980.0,
                    "coordinates": via_med_coords,
                    "cumulative_miles": [0.0, 560.0, 1120.0],
                    "cumulative_seconds": [0.0, 29400.0, 58800.0],
                    "provider": "mapbox",
                    "source": "generated_via",
                    "eta_method": "annotations",
                }
            if call_num == 2:
                _time.sleep(0.05)
                return {
                    "id": "cand-short",
                    "summary": "via I-90",
                    "distance_mi": 1040.0,
                    "duration_min": 950.0,
                    "coordinates": via_short_coords,
                    "cumulative_miles": [0.0, 520.0, 1040.0],
                    "cumulative_seconds": [0.0, 28500.0, 57000.0],
                    "provider": "mapbox",
                    "source": "generated_via",
                    "eta_method": "annotations",
                }
            _time.sleep(2.5)
            return None

    t0 = _time.perf_counter()
    routes, _ = ensure_three_routes(
        FakeSlowProvider(),
        ORIGIN,
        DEST,
        initial,
        grace_seconds=0.3,
        hard_budget_seconds=5.0,
    )
    elapsed = _time.perf_counter() - t0

    assert elapsed < 1.8  # did NOT wait for the 2.5s slow thread
    assert len(routes) == 3
    assert any(r["summary"] == "via I-90" and r["source"] == "generated_via" for r in routes)


@responses.activate
def test_via_snapping_over_30_miles_rejected() -> None:
    """Via candidate whose snapped waypoint is > 30 miles from requested via is rejected."""
    base_coords = [[-87.6298, 41.8781], [-96.0, 41.5], [-104.9903, 39.7392]]
    alt_coords = [[-87.6298, 41.8781], [-96.0, 39.0], [-104.9903, 39.7392]]
    via_coords = [[-87.6298, 41.8781], [-96.0, 43.2], [-104.9903, 39.7392]]

    responses.add(
        responses.GET,
        f"{MAPBOX_DIRECTIONS_URL}/-87.6298,41.8781;-104.9903,39.7392",
        json={
            "code": "Ok",
            "routes": [
                _long_route(base_coords, 1000.0, 900.0, "I-80 W"),
                _long_route(alt_coords, 1100.0, 1000.0, "I-70 W"),
            ],
        },
        status=200,
    )

    import re as _re
    via_route = _long_route(via_coords, 1050.0, 950.0, "I-90 W")
    # Snapped middle waypoint is at lat=35.0, lng=-96.0 (~400+ miles off!)
    responses.add(
        responses.GET,
        _re.compile(r"^https://api\.mapbox\.com/directions/v5/mapbox/driving/[^;]+;[^;]+;[^?]+"),
        json={
            "code": "Ok",
            "waypoints": [
                {"location": [-87.6298, 41.8781]},
                {"location": [-96.0, 35.0]},
                {"location": [-104.9903, 39.7392]},
            ],
            "routes": [via_route],
        },
        status=200,
    )

    result = get_routes_with_provider(ORIGIN, DEST, mapbox_token="pk.test-token")
    assert result["routes_returned"] == 2
    assert any("snap" in d.lower() for d in result["via_diagnostics"])


def test_wave2_runs_only_when_wave1_leaves_fewer_than_three_routes() -> None:
    """Wave 2 runs only when Primary + Wave 1 yield < 3 routes."""
    from trucking.services.routing import ensure_three_routes_parallel

    base_coords = [[-87.6298, 41.8781], [-96.0, 41.5], [-104.9903, 39.7392]]
    via_north = [[-87.6298, 41.8781], [-96.0, 43.2], [-104.9903, 39.7392]]
    via_south = [[-87.6298, 41.8781], [-96.0, 38.5], [-104.9903, 39.7392]]

    class FakeWaveProvider:
        name = "mapbox"

        def __init__(self) -> None:
            self.via_calls = 0

        def get_routes(self, origin, destination):
            return [{
                "id": "route-1",
                "summary": "via I-80 W",
                "distance_mi": 1000.0,
                "duration_min": 900.0,
                "coordinates": base_coords,
                "cumulative_miles": [0.0, 500.0, 1000.0],
                "cumulative_seconds": [0.0, 27000.0, 54000.0],
                "provider": "mapbox",
                "source": "provider_alternative",
                "eta_method": "annotations",
            }]

        def get_route_via(self, origin, via, destination):
            self.via_calls += 1
            # Wave 1 (first 3 calls) returns None; Wave 2 supplies 2 distinct routes
            if self.via_calls <= 3:
                return None
            coords = via_north if self.via_calls == 4 else via_south
            return {
                "id": f"via-{self.via_calls}",
                "summary": f"via Wave2-{self.via_calls}",
                "distance_mi": 1050.0 + self.via_calls,
                "duration_min": 950.0 + self.via_calls,
                "coordinates": coords,
                "cumulative_miles": [0.0, 525.0, 1050.0 + self.via_calls],
                "cumulative_seconds": [0.0, 28500.0, (950.0 + self.via_calls) * 60.0],
                "provider": "mapbox",
                "source": "generated_via",
                "eta_method": "annotations",
                "snapped_via": via,
            }

    prov = FakeWaveProvider()
    res = ensure_three_routes_parallel(prov, ORIGIN, DEST)
    assert len(res["routes"]) == 3
    assert prov.via_calls == 6  # 3 in Wave 1 + 3 in Wave 2
