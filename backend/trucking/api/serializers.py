"""API serializers and request validation for the trucking app."""

from datetime import datetime, timedelta, timezone
import math
from typing import Any

from rest_framework import serializers

from trucking.services.geo import haversine_miles


class LocationSerializer(serializers.Serializer):
    """Serializer for an origin or destination coordinate pair."""

    lat = serializers.FloatField(min_value=-90.0, max_value=90.0)
    lng = serializers.FloatField(min_value=-180.0, max_value=180.0)
    label = serializers.CharField(required=False, allow_blank=True, default="")


class AnalyzeRequestSerializer(serializers.Serializer):
    """Serializer validating POST /api/analyze/ input payloads."""

    origin = LocationSerializer()
    destination = LocationSerializer()
    departure_time = serializers.CharField()
    load_lb = serializers.FloatField(min_value=0.0, max_value=80_000.0)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure_time(self, value: str) -> datetime:
        """Ensure departure_time is timezone-aware ISO and within [-1h, +7d] of now."""
        try:
            dt = datetime.fromisoformat(value)
        except ValueError as exc:
            raise serializers.ValidationError("Invalid ISO-8601 departure_time format.") from exc

        if dt.tzinfo is None or dt.utcoffset() is None:
            raise serializers.ValidationError("departure_time must include a timezone offset or Z.")

        now_utc = datetime.now(timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        if dt_utc < now_utc - timedelta(hours=1):
            raise serializers.ValidationError("departure_time cannot be more than 1 hour in the past.")
        if dt_utc > now_utc + timedelta(days=7):
            raise serializers.ValidationError("departure_time cannot be beyond the 7-day forecast horizon.")
        return dt_utc

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Ensure origin and destination are distinct locations (> 0.5 miles apart)."""
        origin = attrs["origin"]
        dest = attrs["destination"]
        dist = haversine_miles(origin["lat"], origin["lng"], dest["lat"], dest["lng"])
        if dist <= 0.5:
            raise serializers.ValidationError("Origin and destination must be different locations.")
        return attrs


class HeatmapRouteSerializer(serializers.Serializer):
    """Serializer for one route geometry in POST /api/heatmap/."""

    id = serializers.CharField(min_length=1, max_length=100, trim_whitespace=True)
    coordinates = serializers.ListField(min_length=2, max_length=2000)

    def validate_coordinates(self, value: list[Any]) -> list[list[float]]:
        """Ensure each coordinate is a finite [lng, lat] pair within valid ranges."""
        cleaned: list[list[float]] = []
        for idx, pt in enumerate(value):
            if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                raise serializers.ValidationError(f"Coordinate at index {idx} must be [lng, lat].")
            try:
                lng = float(pt[0])
                lat = float(pt[1])
            except (TypeError, ValueError) as exc:
                raise serializers.ValidationError(f"Coordinate at index {idx} must be numeric.") from exc
            if not (math.isfinite(lng) and math.isfinite(lat)):
                raise serializers.ValidationError(f"Coordinate at index {idx} must be finite.")
            if not (-180.0 <= lng <= 180.0) or not (-90.0 <= lat <= 90.0):
                raise serializers.ValidationError(
                    f"Coordinate at index {idx} out of bounds (lng in [-180, 180], lat in [-90, 90])."
                )
            cleaned.append([lng, lat])
        return cleaned


class HeatmapRequestSerializer(serializers.Serializer):
    """Serializer validating stateless POST /api/heatmap/ payloads."""

    routes = serializers.ListField(
        child=HeatmapRouteSerializer(),
        min_length=1,
        max_length=3,
    )
    load_lb = serializers.FloatField(min_value=0.0, max_value=80_000.0)
