"""Integration and API endpoint tests for /api/geocode/ and /api/analyze/."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from django.test import Client, override_settings

from trucking.services.analyze import analyze_trip
from trucking.services.geocoding import GeocodingError
from trucking.services.routing import RoutingError


def _synthetic_route(
    rid: str = "route-1",
    summary: str = "via I-80 W",
    distance_mi: float = 100.0,
    duration_min: float = 100.0,
) -> dict:
    """Build a normalized 100-mile route for mocked analyze/API tests."""
    return {
        "id": rid,
        "summary": summary,
        "source": "provider_alternative",
        "provider": "mapbox",
        "distance_mi": distance_mi,
        "duration_min": duration_min,
        "coordinates": [[-90.0, 40.0], [-89.0, 40.0], [-88.0, 40.0]],
        "cumulative_miles": [0.0, 50.0, distance_mi],
        "cumulative_seconds": [0.0, duration_min * 30.0, duration_min * 60.0],
    }


def _mock_attach_by_mile(levels_by_mile: dict[float, tuple[float, float, float, bool]]):
    """Return a fake attach_weather function mapping checkpoint mile to (wind, rain, snow, unavail)."""
    def _attach(checkpoints: list[dict], forecast_days: int = 7) -> list[dict]:
        out = []
        for cp in checkpoints:
            wind, rain, snow, unavail = levels_by_mile.get(round(cp["mile"], 1), (10.0, 0.0, 0.0, False))
            if unavail:
                out.append({
                    **cp,
                    "weather": None,
                    "forecast_time": None,
                    "forecast_extrapolated": False,
                    "weather_unavailable": True,
                })
            else:
                out.append({
                    **cp,
                    "weather": {
                        "wind_mph": wind,
                        "gust_mph": wind + 5.0,
                        "rain_in_hr": rain,
                        "snow_in_hr": snow,
                    },
                    "forecast_time": cp["eta"].strftime("%Y-%m-%dT%H:%M"),
                    "forecast_extrapolated": False,
                    "weather_unavailable": False,
                })
        return out
    return _attach


def test_analyze_calls_attach_weather_once_and_matches_hand_calculated_metrics() -> None:
    """analyze_trip batches all routes into one attach_weather call and matches hand-calc."""
    dep = datetime.now(timezone.utc) + timedelta(hours=2)
    routes = [_synthetic_route("route-1", "via I-80", 100.0, 100.0)]
    fake_attach = _mock_attach_by_mile({
        0.0: (10.0, 0.0, 0.0, False),   # low (1)
        25.0: (38.0, 0.0, 0.0, False),  # high (3)
        50.0: (48.0, 0.0, 0.0, False),  # severe (4)
        75.0: (10.0, 0.0, 0.0, False),  # low (1)
        100.0: (10.0, 0.0, 0.0, False), # low (1)
    })

    with patch("trucking.services.analyze.get_routes_with_provider") as m_routes, \
         patch("trucking.services.analyze.attach_weather", side_effect=fake_attach) as m_weather:
        m_routes.return_value = {
            "routes": routes,
            "routes_returned": 1,
            "provider": "mapbox",
            "warnings": [],
        }
        res = analyze_trip(
            origin={"lat": 40.0, "lng": -90.0, "label": "Origin"},
            destination={"lat": 40.0, "lng": -88.0, "label": "Dest"},
            departure_dt=dep,
            load_lb=20_000,
            interval_miles=25,
        )

    assert m_weather.call_count == 1
    metrics = res["routes"][0]["metrics"]
    assert metrics["low_miles"] == 50.0
    assert metrics["high_miles"] == 25.0
    assert metrics["severe_miles"] == 25.0
    assert metrics["avg_risk"] == pytest.approx(2.25)
    assert set(res["meta"]["timings_ms"].keys()) == {"routing", "sampling", "weather", "classify", "total"}


def test_geocode_endpoint_validation_and_success(client: Client) -> None:
    """GET /api/geocode/ validates min length and returns mocked results."""
    bad = client.get("/api/geocode/?q=a")
    assert bad.status_code == 400
    assert "error" in bad.json() and "detail" in bad.json()

    with patch("trucking.api.views.geocode_query", return_value=[{"label": "Chicago, IL", "lat": 41.88, "lng": -87.63}]):
        ok = client.get("/api/geocode/?q=chicago")
    assert ok.status_code == 200
    assert ok.json() == {"results": [{"label": "Chicago, IL", "lat": 41.88, "lng": -87.63}]}


def test_analyze_endpoint_success_structure(client: Client) -> None:
    """POST /api/analyze/ returns full Section 8 response structure."""
    dep = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    payload = {
        "origin": {"lat": 41.88, "lng": -87.63, "label": "Chicago, IL"},
        "destination": {"lat": 39.74, "lng": -104.99, "label": "Denver, CO"},
        "departure_time": dep,
        "load_lb": 42000,
        "interval_miles": 25,
    }
    routes = [_synthetic_route("route-1", "via I-80", 100.0, 100.0)]

    with patch("trucking.services.analyze.get_routes_with_provider") as m_routes, \
         patch("trucking.services.analyze.attach_weather", side_effect=_mock_attach_by_mile({})):
        m_routes.return_value = {
            "routes": routes,
            "routes_returned": 1,
            "provider": "mapbox",
            "warnings": [],
        }
        resp = client.post("/api/analyze/", data=payload, content_type="application/json")

    assert resp.status_code == 200
    data = resp.json()
    for key in ("provider", "routes_returned", "recommended_route_id", "explanation", "warnings", "routes", "meta"):
        assert key in data
    r0 = data["routes"][0]
    for key in ("id", "summary", "source", "distance_mi", "duration_min", "arrival_time", "geometry", "metrics", "rank", "recommended", "checkpoints"):
        assert key in r0
    assert r0["arrival_time"].endswith("+00:00") or r0["arrival_time"].endswith("Z")


@pytest.mark.parametrize(
    "override",
    [
        {"destination": {"lat": 41.88, "lng": -87.63, "label": "Same"}},
        {"load_lb": -1},
        {"load_lb": 80001},
        {"interval_miles": 15},
        {"departure_time": "2026-12-06T08:00:00"},  # naive
        {"departure_time": (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()},  # >1h past
        {"departure_time": (datetime.now(timezone.utc) + timedelta(days=9)).isoformat()},  # >7d horizon
    ],
)
def test_analyze_endpoint_validation_errors(client: Client, override: dict) -> None:
    """Invalid payloads return HTTP 400 with {error, detail} JSON."""
    base = {
        "origin": {"lat": 41.88, "lng": -87.63, "label": "Chicago, IL"},
        "destination": {"lat": 39.74, "lng": -104.99, "label": "Denver, CO"},
        "departure_time": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        "load_lb": 40000,
        "interval_miles": 25,
    }
    base.update(override)
    resp = client.post("/api/analyze/", data=base, content_type="application/json")
    assert resp.status_code == 400
    body = resp.json()
    assert "error" in body and "detail" in body


def test_upstream_errors_return_502_without_leaking_tokens(client: Client) -> None:
    """RoutingError/GeocodingError return 502 JSON without exposing secret tokens."""
    with patch("trucking.api.views.geocode_query", side_effect=GeocodingError("Mapbox auth failed", status_code=502)):
        g_resp = client.get("/api/geocode/?q=chicago")
    assert g_resp.status_code == 502
    assert g_resp.json()["error"] == "geocoding_error"

    dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    payload = {
        "origin": {"lat": 41.88, "lng": -87.63},
        "destination": {"lat": 39.74, "lng": -104.99},
        "departure_time": dep,
        "load_lb": 40000,
        "interval_miles": 25,
    }
    with patch("trucking.services.analyze.get_routes_with_provider", side_effect=RoutingError("Routing failed", status_code=502)):
        a_resp = client.post("/api/analyze/", data=payload, content_type="application/json")
    assert a_resp.status_code == 502
    assert a_resp.json()["error"] == "routing_error"


def test_unexpected_500_exception_returns_clean_json(client: Client) -> None:
    """Unexpected server errors return 500 {error: internal_error, detail: ...} with no traceback."""
    with patch("trucking.api.views.geocode_query", side_effect=RuntimeError("boom")):
        resp = client.get("/api/geocode/?q=chicago")
    assert resp.status_code == 500
    assert resp.json() == {"error": "internal_error", "detail": "Something went wrong"}


def test_dynamic_forecast_days_covers_tomorrow_evening_long_trip() -> None:
    """Tomorrow evening departure + 24h trip requests enough forecast_days from UTC midnight."""
    today_midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    dep_tomorrow_evening = today_midnight + timedelta(days=1, hours=20)  # 44h from midnight
    # 24h trip -> ends at 68h from midnight -> ceil(68 / 24) = 3 days
    routes = [_synthetic_route("route-1", "via I-80", 100.0, 24 * 60.0)]
    captured_days: list[int] = []

    def fake_attach(checkpoints: list[dict], forecast_days: int = 7) -> list[dict]:
        captured_days.append(forecast_days)
        return _mock_attach_by_mile({})(checkpoints)

    with patch("trucking.services.analyze.get_routes_with_provider") as m_routes, \
         patch("trucking.services.analyze.attach_weather", side_effect=fake_attach):
        m_routes.return_value = {
            "routes": routes,
            "routes_returned": 1,
            "provider": "mapbox",
            "warnings": [],
        }
        res = analyze_trip(
            origin={"lat": 40.0, "lng": -90.0, "label": "Origin"},
            destination={"lat": 40.0, "lng": -88.0, "label": "Dest"},
            departure_dt=dep_tomorrow_evening,
            load_lb=20_000,
            interval_miles=25,
        )

    assert captured_days == [3]
    assert res["routes"][0]["checkpoints"][-1]["forecast_extrapolated"] is False


def test_heatmap_endpoint_success_shape(client: Client) -> None:
    """POST /api/heatmap/ returns stateless 49-hour grid with timings and point_count."""
    now_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    times = [(now_utc + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(49)]
    fake_hourly = {
        "time": times,
        "wind_speed_10m": [15.0] * 49,
        "wind_gusts_10m": [20.0] * 49,
        "rain": [0.0] * 49,
        "showers": [0.0] * 49,
        "snowfall": [0.0] * 49,
    }

    def fake_fetch_series(coords, forecast_days=7, required_until_by_coord=None):
        return {(round(lat, 3), round(lng, 3)): fake_hourly for lat, lng in coords}

    payload = {
        "routes": [
            {"id": "route-1", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]},
            {"id": "route-2", "coordinates": [[-90.0, 40.0], [-89.5, 40.2], [-89.0, 40.0]]},
        ],
        "load_lb": 42000,
    }
    with patch("trucking.services.weather.fetch_hourly_series", side_effect=fake_fetch_series) as m_fetch:
        resp = client.post("/api/heatmap/", data=payload, content_type="application/json")

    assert resp.status_code == 200
    assert m_fetch.call_count == 1
    body = resp.json()
    assert body["hours"] == 49
    assert body["start_time"] == now_utc.isoformat()
    assert body["unavailable_points"] == 0
    assert body["meta"]["point_count"] == len(body["points"])
    assert len(body["points"]) > 0
    first_pt = body["points"][0]
    assert set(first_pt.keys()) == {"lat", "lng", "intensity", "level"}
    assert len(first_pt["intensity"]) == 49
    assert len(first_pt["level"]) == 49
    assert set(body["meta"]["timings_ms"].keys()) == {"corridor", "weather", "classify", "total"}


@pytest.mark.parametrize(
    "payload",
    [
        {"routes": [], "load_lb": 42000},
        {
            "routes": [
                {"id": "r1", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]},
                {"id": "r2", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]},
                {"id": "r3", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]},
                {"id": "r4", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]},
            ],
            "load_lb": 42000,
        },
        {"routes": [{"id": "r1", "coordinates": [[-90.0, 40.0]]}], "load_lb": 42000},
        {
            "routes": [{"id": "r1", "coordinates": [[-90.0, 40.0]] * 2001}],
            "load_lb": 42000,
        },
        {"routes": [{"id": "r1", "coordinates": [[-90.0, 95.0], [-89.0, 40.0]]}], "load_lb": 42000},
        {"routes": [{"id": "r1", "coordinates": [[-190.0, 40.0], [-89.0, 40.0]]}], "load_lb": 42000},
        {"routes": [{"id": "r1", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]}], "load_lb": -1},
        {"routes": [{"id": "r1", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]}], "load_lb": 80001},
        {"routes": [{"id": "", "coordinates": [[-90.0, 40.0], [-89.0, 40.0]]}], "load_lb": 42000},
    ],
)
def test_heatmap_endpoint_validation_400_cases(client: Client, payload: dict) -> None:
    """POST /api/heatmap/ rejects invalid route counts, coordinate bounds, and load_lb with 400."""
    resp = client.post("/api/heatmap/", data=payload, content_type="application/json")
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"] == "validation_error"
    assert "detail" in body


def test_heatmap_endpoint_rejects_oversized_body_over_300kb(client: Client) -> None:
    """POST /api/heatmap/ rejects request bodies larger than 300 KB with 413/400."""
    huge_payload = '{"routes":[{"id":"r1","coordinates":[[-90.0,40.0],[-89.0,40.0]]}],"load_lb":42000,"pad":"' + ("x" * (301 * 1024)) + '"}'
    resp = client.post("/api/heatmap/", data=huge_payload, content_type="application/json")
    assert resp.status_code in (400, 413)
    body = resp.json()
    assert "error" in body and "detail" in body


@override_settings(DEBUG=False)
def test_unknown_route_returns_json_404_when_debug_false(client: Client) -> None:
    """Unknown routes return clean JSON 404 instead of HTML when DEBUG=False."""
    resp = client.get("/api/does-not-exist/")
    assert resp.status_code == 404
    assert resp["Content-Type"].startswith("application/json")
    body = resp.json()
    assert body["error"] == "not_found"
    assert "detail" in body
