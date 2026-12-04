"""Unit tests for US-only geocoding using mocked HTTP responses."""

import logging

import pytest
import responses
from django.core.cache import cache

from trucking.services.geocoding import (
    MAPBOX_GEOCODE_V6_URL,
    NOMINATIM_URL,
    GeocodingError,
    geocode_query,
)


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Ensure LocMemCache is clean before each test."""
    cache.clear()


@responses.activate
def test_mapbox_v6_geocoding_returns_max_5_us_results() -> None:
    """Mapbox v6 /search/geocode/v6/forward parses full_address and [lng, lat]."""
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-87.6298 + i * 0.01, 41.8781]},
            "properties": {
                "full_address": f"Chicago Location {i}, IL, United States",
                "name": f"Chicago Location {i}",
            },
        }
        for i in range(7)
    ]
    responses.add(
        responses.GET,
        MAPBOX_GEOCODE_V6_URL,
        json={"type": "FeatureCollection", "features": features},
        status=200,
    )

    results = geocode_query("chicago", mapbox_token="pk.test-token")

    assert len(results) == 5
    assert results[0] == {
        "label": "Chicago Location 0, IL, United States",
        "lat": 41.8781,
        "lng": -87.6298,
    }
    sent_params = responses.calls[0].request.params
    assert sent_params["country"] == "us"
    assert sent_params["limit"] == "5"


@responses.activate
def test_geocoding_cache_hit_avoids_second_http_call() -> None:
    """Repeated geocoding query hits 10-minute cache."""
    responses.add(
        responses.GET,
        MAPBOX_GEOCODE_V6_URL,
        json={
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [-104.9903, 39.7392]},
                    "properties": {"name": "Denver", "place_formatted": "Colorado, United States"},
                }
            ],
        },
        status=200,
    )

    first = geocode_query("Denver", mapbox_token="pk.test-token")
    second = geocode_query("  denver ", mapbox_token="pk.test-token")

    assert len(responses.calls) == 1
    assert first == second
    assert first[0]["label"] == "Denver, Colorado, United States"


@responses.activate
def test_geocoding_401_does_not_leak_token(caplog: pytest.LogCaptureFixture) -> None:
    """401 invalid token raises GeocodingError without leaking token."""
    secret = "pk.secret-geocode-token"
    responses.add(
        responses.GET,
        MAPBOX_GEOCODE_V6_URL,
        json={"message": "Unauthorized"},
        status=401,
    )

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(GeocodingError) as exc_info:
            geocode_query("chicago", mapbox_token=secret)

    assert secret not in str(exc_info.value)
    assert secret not in caplog.text


@responses.activate
def test_missing_token_falls_back_to_nominatim_with_user_agent() -> None:
    """Without MAPBOX_TOKEN, geocoding falls back to Nominatim with US filter and User-Agent."""
    responses.add(
        responses.GET,
        NOMINATIM_URL,
        json=[
            {"display_name": "Chicago, Cook County, Illinois, United States", "lat": "41.8755616", "lon": "-87.6244212"}
        ],
        status=200,
    )

    results = geocode_query("chicago", mapbox_token="")

    assert len(results) == 1
    assert results[0]["label"] == "Chicago, Cook County, Illinois, United States"
    assert results[0]["lat"] == pytest.approx(41.8755616)
    assert results[0]["lng"] == pytest.approx(-87.6244212)
    req = responses.calls[0].request
    assert "User-Agent" in req.headers
    assert req.params["countrycodes"] == "us"
    assert req.params["limit"] == "5"
