"""Root URL configuration for the Spotter Weather-Aware Truck Routing API."""

from django.urls import include, path

urlpatterns = [
    path("api/", include("trucking.api.urls")),
]
