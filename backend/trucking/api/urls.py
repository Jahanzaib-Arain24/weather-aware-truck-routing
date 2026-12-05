"""API URL routes for the trucking app."""

from django.urls import path
from trucking.api.views import analyze_view, geocode_view, health_view, heatmap_view

urlpatterns = [
    path("health/", health_view, name="health"),
    path("geocode/", geocode_view, name="geocode"),
    path("analyze/", analyze_view, name="analyze"),
    path("heatmap/", heatmap_view, name="heatmap"),
]
