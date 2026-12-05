"""Manual management command to inspect live /api/heatmap/ pipeline against Open-Meteo."""

import json
from typing import Any

from django.core.management.base import BaseCommand

from trucking.services.heatmap import generate_heatmap

SAMPLE_ROUTES: list[dict[str, Any]] = [
    {
        "id": "route-1",
        "coordinates": [
            [-87.6298, 41.8781],  # Chicago, IL
            [-90.5787, 41.5236],  # Davenport, IA
            [-93.6250, 41.5868],  # Des Moines, IA
            [-95.9345, 41.2565],  # Omaha, NE
            [-100.7654, 41.1239], # North Platte, NE
            [-104.9903, 39.7392], # Denver, CO
        ],
    },
    {
        "id": "route-2",
        "coordinates": [
            [-87.6298, 41.8781],
            [-89.6501, 39.7817],  # Springfield, IL
            [-94.5786, 39.0997],  # Kansas City, MO
            [-99.3268, 38.8792],  # Hays, KS
            [-104.9903, 39.7392],
        ],
    },
    {
        "id": "route-3",
        "coordinates": [
            [-87.6298, 41.8781],
            [-90.5787, 41.5236],
            [-96.7026, 40.8136],  # Lincoln, NE
            [-102.2735, 40.0680], # Wray, CO
            [-104.9903, 39.7392],
        ],
    },
]


class Command(BaseCommand):
    """Run generate_heatmap against live Open-Meteo and print summary stats."""

    help = "Run live Open-Meteo heatmap check on 3 Chicago->Denver corridor geometries."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--load", type=float, default=42000.0, help="Truck load in lb (default: 42000)")

    def handle(self, *args: Any, **options: Any) -> None:
        load_lb: float = options["load"]
        result = generate_heatmap(SAMPLE_ROUTES, load_lb=load_lb)
        payload_bytes = len(json.dumps(result).encode("utf-8"))

        self.stdout.write(f"point_count: {result['meta']['point_count']}")
        self.stdout.write(f"unavailable_points: {result['unavailable_points']}")
        self.stdout.write(f"start_time: {result['start_time']}")
        self.stdout.write(f"hours: {result['hours']}")
        self.stdout.write(f"response_size_kb: {payload_bytes / 1024:.2f}")
        self.stdout.write(f"timings_ms: {result['meta']['timings_ms']}")

        pts = result["points"]
        sample_indices = [0, len(pts) // 2, len(pts) - 1] if len(pts) >= 3 else list(range(len(pts)))
        for idx in sample_indices:
            pt = pts[idx]
            self.stdout.write(
                f"point[{idx}] ({pt['lat']}, {pt['lng']}) 49h levels: {pt['level']}"
            )
