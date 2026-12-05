"""Root URL configuration for the Spotter Weather-Aware Truck Routing API."""

from django.http import JsonResponse
from django.urls import include, path


def json_not_found_handler(request, exception=None):
    """Return clean JSON for 404 responses when DEBUG=False."""
    return JsonResponse(
        {"error": "not_found", "detail": "Endpoint not found."},
        status=404,
    )


def json_server_error_handler(request):
    """Return clean JSON for unhandled 500 responses when DEBUG=False."""
    return JsonResponse(
        {"error": "internal_error", "detail": "Something went wrong"},
        status=500,
    )


handler404 = "config.urls.json_not_found_handler"
handler500 = "config.urls.json_server_error_handler"

urlpatterns = [
    path("api/", include("trucking.api.urls")),
]
