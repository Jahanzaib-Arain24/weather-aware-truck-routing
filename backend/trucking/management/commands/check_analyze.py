"""Manual management command to run a full live trip analysis end-to-end."""

from datetime import datetime, time as dt_time, timedelta
import json
from typing import Any
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError

from trucking.services.analyze import analyze_trip
from trucking.services.geocoding import GeocodingError, geocode_query
from trucking.services.routing import RoutingError


class Command(BaseCommand):
    """Run full live Mapbox + Open-Meteo trip analysis and print metrics, timings, and size."""

    help = "Run full end-to-end weather-aware route analysis for a US trip."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--origin", default="Chicago, IL", help="Origin city/address")
        parser.add_argument("--destination", default="Denver, CO", help="Destination city/address")
        parser.add_argument(
            "--departure",
            default=None,
            help="Timezone-aware ISO departure (default: tomorrow 08:00 America/Chicago)",
        )
        parser.add_argument("--load", type=float, default=42000.0, help="Load weight in lb")
        parser.add_argument(
            "--interval",
            type=int,
            default=25,
            choices=[10, 25, 50],
            help="Weather sampling interval in miles (10, 25, or 50)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["departure"]:
            dep_dt = datetime.fromisoformat(options["departure"])
            if dep_dt.tzinfo is None:
                raise CommandError("--departure must include a timezone offset (e.g. -06:00).")
        else:
            chi_tz = ZoneInfo("America/Chicago")
            tomorrow = datetime.now(chi_tz).date() + timedelta(days=1)
            dep_dt = datetime.combine(tomorrow, dt_time(8, 0), tzinfo=chi_tz)

        try:
            origin = geocode_query(options["origin"])[0]
            dest = geocode_query(options["destination"])[0]
            result = analyze_trip(
                origin=origin,
                destination=dest,
                departure_dt=dep_dt,
                load_lb=options["load"],
                interval_miles=options["interval"],
            )
        except (GeocodingError, RoutingError, IndexError) as exc:
            raise CommandError(str(exc)) from exc

        payload_kb = len(json.dumps(result).encode("utf-8")) / 1024.0
        self.stdout.write(
            f"Analysis: {origin['label']} -> {dest['label']} | "
            f"Departure: {dep_dt.isoformat()} | Load: {options['load']:,.0f} lb | Interval: {options['interval']} mi"
        )
        self.stdout.write(
            f"Provider: {result['provider']} | Routes returned: {result['routes_returned']} | "
            f"JSON size: {payload_kb:.1f} KB"
        )
        self.stdout.write(f"Explanation: {result['explanation']}")

        if result["warnings"]:
            for w in result["warnings"]:
                self.stdout.write(self.style.WARNING(f"Warning: {w}"))

        for r in result["routes"]:
            m = r["metrics"]
            tag = " [RECOMMENDED]" if r["recommended"] else ""
            hours, mins = divmod(int(round(r["duration_min"])), 60)
            self.stdout.write(
                f"  Rank {r['rank']}{tag}: {r['summary']} — {r['distance_mi']:.1f} mi, {hours}h {mins:02d}m | "
                f"low={m['low_miles']} mod={m['moderate_miles']} high={m['high_miles']} "
                f"sev={m['severe_miles']} nt={m['no_travel_miles']} unk={m['unknown_miles']} | "
                f"avg_risk={m['avg_risk']}"
            )

        self.stdout.write(f"Timings (ms): {result['meta']['timings_ms']}")
