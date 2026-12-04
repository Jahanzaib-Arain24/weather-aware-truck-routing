"""API views for the trucking app."""

from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response


@api_view(["GET"])
def health_view(request: Request) -> Response:
    """Return service health status."""
    return Response({"status": "ok"})
