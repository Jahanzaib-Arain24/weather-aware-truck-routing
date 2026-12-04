"""App configuration for trucking."""

from django.apps import AppConfig


class TruckingConfig(AppConfig):
    """Django AppConfig for the trucking application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "trucking"
