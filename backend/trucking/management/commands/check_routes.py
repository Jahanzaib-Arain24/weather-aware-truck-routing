"""Manual management command to inspect live routes between two US cities."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from trucking.services.geocoding import GeocodingError, geocode_query
from trucking.services.routing import RoutingError, get_routes_with_provider


class Command(BaseCommand):
    """Fetch and print route options between origin and destination."""

    help = "Fetch up to 3 route options between two US places using configured provider."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--origin",
            default="Chicago, IL",
            help="Origin city/address (default: Chicago, IL)",
        )
        parser.add_argument(
            "--destination",
            default="Denver, CO",
            help="Destination city/address (default: Denver, CO)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        origin_q = options["origin"]
        dest_q = options["destination"]

        try:
            origin_matches = geocode_query(origin_q)
            dest_matches = geocode_query(dest_q)
        except GeocodingError as exc:
            raise CommandError(str(exc)) from exc

        if not origin_matches:
            raise CommandError(f"Could not geocode origin: {origin_q}")
        if not dest_matches:
            raise CommandError(f"Could not geocode destination: {dest_q}")

        origin = origin_matches[0]
        destination = dest_matches[0]
        self.stdout.write(f"Origin:      {origin['label']} ({origin['lat']:.4f}, {origin['lng']:.4f})")
        self.stdout.write(f"Destination: {destination['label']} ({destination['lat']:.4f}, {destination['lng']:.4f})")

        try:
            result = get_routes_with_provider(origin, destination)
        except RoutingError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(f"Provider:    {result['provider']}")
        for warning in result["warnings"]:
            self.stdout.write(self.style.WARNING(f"Warning:     {warning}"))

        for route in result["routes"]:
            total_min = int(round(route["duration_min"]))
            hours, mins = divmod(total_min, 60)
            self.stdout.write(
                f"  [{route['id']}] {route['summary']} — "
                f"{route['distance_mi']:.1f} mi, {hours}h {mins:02d}m"
            )
