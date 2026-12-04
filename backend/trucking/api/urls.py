"""API URL routes for the trucking app."""

from django.urls import path
from trucking.api.views import health_view

urlpatterns = [
    path("health/", health_view, name="health"),
]
