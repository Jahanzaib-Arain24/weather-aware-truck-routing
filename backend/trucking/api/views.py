"""Thin API views for health, geocoding, and route weather analysis."""

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from trucking.api.serializers import AnalyzeRequestSerializer
from trucking.services.analyze import analyze_trip
from trucking.services.geocoding import geocode_query


@api_view(["GET"])
def health_view(request: Request) -> Response:
    """Return service health status."""
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode_view(request: Request) -> Response:
    """Search US places matching query parameter `q` (min 2 characters, max 5 results)."""
    query = (request.query_params.get("q") or "").strip()
    if len(query) < 2:
        return Response(
            {"error": "validation_error", "detail": "Query parameter 'q' must be at least 2 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    results = geocode_query(query)
    return Response({"results": results})


@api_view(["POST"])
def analyze_view(request: Request) -> Response:
    """Analyze routes, ETA weather checkpoints, risk metrics, and recommendation."""
    serializer = AnalyzeRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    result = analyze_trip(
        origin=data["origin"],
        destination=data["destination"],
        departure_dt=data["departure_time"],
        load_lb=data["load_lb"],
        interval_miles=data["interval_miles"],
    )
    return Response(result)
