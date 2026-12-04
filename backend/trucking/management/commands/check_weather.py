"""Manual management command to inspect live 24-hour Open-Meteo weather data."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from trucking.services.weather import _round_coord, fetch_hourly_series


class Command(BaseCommand):
    """Fetch and print 24 hours of live Open-Meteo weather for a coordinate."""

    help = "Fetch live 24-hour Open-Meteo forecast for a lat/lng coordinate."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--lat", type=float, default=41.88, help="Latitude (default: 41.88)")
        parser.add_argument("--lng", type=float, default=-87.63, help="Longitude (default: -87.63)")

    def handle(self, *args: Any, **options: Any) -> None:
        lat: float = options["lat"]
        lng: float = options["lng"]

        series_map = fetch_hourly_series([(lat, lng)])
        hourly = series_map.get(_round_coord(lat, lng))
        if hourly is None:
            raise CommandError("Failed to fetch Open-Meteo forecast for the given coordinates.")

        times = hourly["time"][:24]
        winds = hourly["wind_speed_10m"][:24]
        gusts = hourly["wind_gusts_10m"][:24]
        rains = hourly["rain"][:24]
        showers = hourly["showers"][:24]
        snows = hourly["snowfall"][:24]

        self.stdout.write(f"Open-Meteo 24h forecast for ({lat:.2f}, {lng:.2f}) [UTC]:")
        self.stdout.write("Time (UTC)        | Wind (mph) | Gust (mph) | Rain (in/hr) | Snow (in/hr)")
        for t, w, g, r, sh, sn in zip(times, winds, gusts, rains, showers, snows):
            rain_total = float(r) + float(sh)
            self.stdout.write(
                f"{t:<17} | {float(w):>10.1f} | {float(g):>10.1f} | {rain_total:>12.3f} | {float(sn):>12.3f}"
            )

        realistic = (
            all(0.0 <= float(w) <= 100.0 for w in winds)
            and all(0.0 <= float(r) + float(sh) <= 10.0 for r, sh in zip(rains, showers))
            and all(0.0 <= float(sn) <= 20.0 for sn in snows)
        )
        status = "REALISTIC (within expected physical ranges)" if realistic else "OUT OF RANGE"
        self.stdout.write(f"Sanity check: {status}")
