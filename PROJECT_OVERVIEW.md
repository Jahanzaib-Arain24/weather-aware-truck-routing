# Project Overview — Spotter Weather-Aware Truck Routing

An architectural and algorithmic reference for the Spotter Weather-Aware Truck Routing application, grounded in the implemented backend services, API views, and React frontend modules.

---

## 1. Problem and Goals

Long-haul commercial trucking corridors span hundreds or thousands of miles across changing weather systems. A route that is fastest under clear skies can cross severe crosswinds, heavy rain, or snowstorms hours after departure. Standard navigation apps optimize for distance or traffic without accounting for **when** a truck reaches each segment or how **cargo weight** amplifies wind hazard.

This system addresses that gap with four core goals:
1. **ETA-accurate weather evaluation:** Evaluate weather along each candidate route at the forecast hour matching the truck's estimated arrival time at every checkpoint, rather than using departure-time weather everywhere.
2. **Load-sensitive risk classification:** Combine sustained wind, rainfall, and snowfall with truck load weight (`0–80,000 lb`) using transparent, deterministic thresholds and explicit handling of missing upstream data.
3. **Safety-first route comparison:** Guarantee up to three distinct US driving routes (using geometrically filtered via-point alternatives when the routing provider returns fewer than three) and rank them by severe hazard exposure before travel time.
4. **Corridor-wide situational awareness:** Provide a stateless 48-hour (`0` to `+48h`, 49-hour slice) weather risk heatmap along the route corridors with zero-network client-side time scrubbing.

---

## 2. System Architecture

```mermaid
flowchart LR
    Browser["Browser (React 18 + Vite + Leaflet on Netlify)"]

    subgraph DjangoAPI["Django 5 + DRF API (Render)"]
        Health["GET /api/health/"]
        Geocode["GET /api/geocode/"]
        Analyze["POST /api/analyze/"]
        Heatmap["POST /api/heatmap/"]

        subgraph AnalyzePipeline["Analyze Pipeline (services/analyze.py)"]
            Routing["routing.py (Mapbox v5 / OSRM)"]
            Sampling["sampling.py (ETA + owned_miles)"]
            Weather["weather.py (batch <=50, 30m cache)"]
            Risk["risk.py (classify + load rules)"]
            Recommend["recommend.py (metrics + rank + explain)"]
            Routing --> Sampling --> Weather --> Risk --> Recommend
        end

        subgraph HeatmapPipeline["Heatmap Pipeline (services/heatmap.py)"]
            Corridor["generate_corridor_points (<=150 pts)"]
            HWeather["fetch_hourly_series (49h window)"]
            HClassify["classify() + INTENSITY_BY_LEVEL"]
            Corridor --> HWeather --> HClassify
        end

        Analyze --> AnalyzePipeline
        Heatmap --> HeatmapPipeline
    end

    Mapbox["Mapbox Directions v5 & Geocoding v6 (OSRM / Nominatim fallback)"]
    CFProxy["Cloudflare Worker Proxy (optional, edge cache 900s)"]
    OpenMeteo["Open-Meteo Forecast API"]

    Browser -->|"GET /api/health/, /api/geocode/"| DjangoAPI
    Browser -->|"POST /api/analyze/"| Analyze
    Browser -->|"POST /api/heatmap/ (lazy)"| Heatmap
    Geocode --> Mapbox
    Routing --> Mapbox
    Weather -->|"OPEN_METEO_BASE_URL + X-Proxy-Key"| CFProxy --> OpenMeteo
    HWeather --> CFProxy
```

---

## 3. Backend Services

All business logic lives in pure, framework-independent Python functions under `backend/trucking/services/`, while `backend/trucking/api/` handles HTTP parsing, validation, and error serialization.

| Module | Responsibility |
|---|---|
| [`backend/trucking/services/risk.py`](backend/trucking/services/risk.py) | Pure weather and load risk classifier (`classify`, `wind_level`, `rain_level`, `snow_level`). Produces `level`, numeric `score` (`1–5`), `drivers`, `load_rule_applied`, and `reason`. |
| [`backend/trucking/services/geo.py`](backend/trucking/services/geo.py) | Haversine distance (`EARTH_RADIUS_MILES = 3958.8`), linear polyline interpolation (`interpolate_point_at_mile` with `bisect_right`), iterative Douglas-Peucker simplification (`simplify_polyline`), perpendicular via-point offsets (`line_offset_via_points`), directional `route_overlap_ratio`, and `backtracking_fraction`. |
| [`backend/trucking/services/sampling.py`](backend/trucking/services/sampling.py) | Places checkpoints at mile `0`, multiples of `interval_miles`, and `total_miles` (`DESTINATION_EPSILON_MILES = 0.01`), computes each checkpoint's UTC `eta` from `cumulative_seconds`, and calculates `owned_miles`. |
| [`backend/trucking/services/routing.py`](backend/trucking/services/routing.py) | `RoutingProvider` interface with `MapboxProvider` (Directions v5, `annotations=duration,distance`) and `OsrmProvider` fallback. Implements `ensure_three_routes_parallel` (primary + Wave 1 concurrent via-candidates, Wave 2 if `< 3` routes, 10 s hard budget), per-thread `requests.Session`, and 10-minute `LocMemCache`. |
| [`backend/trucking/services/geocoding.py`](backend/trucking/services/geocoding.py) | US-only (`country=us`, `MAX_RESULTS = 5`) place autocomplete via Mapbox Geocoding v6 with Nominatim fallback (`User-Agent` header), SHA-256 cache keys, and 10-minute `LocMemCache`. |
| [`backend/trucking/services/weather.py`](backend/trucking/services/weather.py) | Deduplicates coordinates to 3 decimal places, batches up to `50` locations per Open-Meteo request (`MAX_WORKERS = 5`), caches full hourly series for 30 minutes (`WEATHER_CACHE_TTL = 1800`), refetches if cached horizon does not cover ETA, selects nearest UTC hour (`select_hour_index`), and handles optional Cloudflare proxy headers (`X-Proxy-Key`). |
| [`backend/trucking/services/recommend.py`](backend/trucking/services/recommend.py) | Aggregates mile-weighted `metrics` per route (`compute_route_metrics`), sorts routes by the ascending 5-tuple (`rank_routes`), and builds deterministic plain-English explanations (`build_explanation`). |
| [`backend/trucking/services/analyze.py`](backend/trucking/services/analyze.py) | Orchestrates `analyze_trip`: routing → checkpoint sampling on full-resolution geometry → single batched `attach_weather` across all routes → classification → metrics & ranking → Douglas-Peucker simplification (`<= 1500` points) → `meta.timings_ms`. |
| [`backend/trucking/services/heatmap.py`](backend/trucking/services/heatmap.py) | Stateless corridor sampling (`<= 150` points via `SPACING_LADDER_MI`), 49-hour UTC slice (`HOURS_WINDOW = 49`), per-hour `classify()` mapping to `INTENSITY_BY_LEVEL`, and `meta.timings_ms`. |
| [`backend/trucking/api/views.py`](backend/trucking/api/views.py) | Thin DRF `@api_view` endpoints: `health_view`, `geocode_view`, `analyze_view`, `heatmap_view` (enforces `300 KB` body cap). |
| [`backend/trucking/api/serializers.py`](backend/trucking/api/serializers.py) | Validates coordinates, timezone-aware `departure_time` within `[-1h, +7d]` of UTC now, `load_lb` in `[0, 80000]`, `interval_miles` in `{10, 25, 50}`, origin/destination separation (`> 0.5 mi`), and stateless heatmap route geometries (`1–3` routes, `2–2000` points each). |
| [`backend/trucking/api/exceptions.py`](backend/trucking/api/exceptions.py) | `custom_exception_handler` returning consistent `{error, detail}` JSON for `RoutingError`, `GeocodingError`, DRF validation errors, and unhandled 500 errors without leaking tracebacks. |

---

## 4. Frontend Modules

The frontend is a React 18 + Vite + Tailwind CSS application using `react-leaflet` v4 and `leaflet.heat`.

| Module | Responsibility |
|---|---|
| [`frontend/src/App.jsx`](frontend/src/App.jsx) | Top-level layout (380 px sidebar + map from `lg` up, stacked on mobile), `selectedRouteId` state, warm-up banner (`> 4s` health check), and wiring between search, route list, map, and heatmap slider. |
| [`frontend/src/api/client.js`](frontend/src/api/client.js) | Fetch client reading `VITE_API_BASE_URL` with `AbortController` support and a 60 s request timeout. |
| [`frontend/src/hooks/useAnalyze.js`](frontend/src/hooks/useAnalyze.js) | Manages trip analysis requests, cancels in-flight requests on re-submit, tracks loading stages, and exposes retry/error state. |
| [`frontend/src/hooks/useHeatmap.js`](frontend/src/hooks/useHeatmap.js) | Lazy-fetches `POST /api/heatmap/` after routes render, manages visibility toggle, cancels stale requests on new analysis, and handles retry/errors. |
| [`frontend/src/lib/riskColors.js`](frontend/src/lib/riskColors.js) | Single source of truth for the 6 risk states (`low`, `moderate`, `high`, `severe`, `no_travel`, `unknown`) colors and display labels. |
| [`frontend/src/lib/heatmapHelpers.js`](frontend/src/lib/heatmapHelpers.js) | `downsampleCoordinates` (cap 600 pts/route), `buildHeatmapRequestPayload`, `toHeatLatLngs`, `reduceToMaxPerCell` (`0.25°` grid), `zoomToHeatRadius`, `guardHeatLayerRedraw`, `formatHeatmapTimestamp`, and `getInitialHeatmapHourIndex`. |
| [`frontend/src/lib/mapHelpers.js`](frontend/src/lib/mapHelpers.js) | Route color palette, checkpoint thinning for non-selected routes (`<= 60` markers), and map bounds/formatting helpers. |
| [`frontend/src/lib/format.js`](frontend/src/lib/format.js) | Distance, duration, ETA, and consecutive-duplicate road name collapsing (`"US 36 / US 36"` → `"US 36"`). |
| [`frontend/src/lib/geocodeCache.js`](frontend/src/lib/geocodeCache.js) | Client-side autocomplete query cache to avoid redundant `/api/geocode/` calls. |
| [`frontend/src/lib/warmup.js`](frontend/src/lib/warmup.js) | Initial `GET /api/health/` ping to wake sleeping free-tier backend instances and trigger the warm-up notice after 4 seconds. |
| [`frontend/src/components/SearchForm.jsx`](frontend/src/components/SearchForm.jsx) | Origin/destination inputs, departure datetime (device timezone), load weight (`lb`), checkpoint interval (`10`/`25`/`50` mi), and inline validation. |
| [`frontend/src/components/PlaceAutocomplete.jsx`](frontend/src/components/PlaceAutocomplete.jsx) | Debounced, keyboard-accessible US place autocomplete dropdown. |
| [`frontend/src/components/RouteList.jsx`](frontend/src/components/RouteList.jsx) & [`RouteCard.jsx`](frontend/src/components/RouteCard.jsx) | Ranked route cards (`#1–#3`) with recommendation banner, explanation, mile-by-risk breakdown, and selection sync. |
| [`frontend/src/components/MapView.jsx`](frontend/src/components/MapView.jsx) | `react-leaflet` SVG-rendered map with explicit pane z-order (`routes-hit` 405, `routes-other` 410, `routes-recommended` 420, `routes-selected` 430, `checkpoints-pane` 450, `endpoints-pane` 460), wide click targets, and sticky route hover tooltips. |
| [`frontend/src/components/CheckpointMarker.jsx`](frontend/src/components/CheckpointMarker.jsx) | Memoized (`React.memo`) circle markers displaying ETA, wind/gusts, rain, snow, and risk reason in popups. |
| [`frontend/src/components/HeatmapLayer.jsx`](frontend/src/components/HeatmapLayer.jsx) & [`TimeSlider.jsx`](frontend/src/components/TimeSlider.jsx) | `leaflet.heat` overlay (`pointer-events: none`, `max: 1.8`, `blur: 18`) and `requestAnimationFrame`-throttled `0–48h` scrubber. |
| [`frontend/src/components/MapLegend.jsx`](frontend/src/components/MapLegend.jsx), [`RiskBadge.jsx`](frontend/src/components/RiskBadge.jsx), [`Skeletons.jsx`](frontend/src/components/Skeletons.jsx), [`ErrorBanner.jsx`](frontend/src/components/ErrorBanner.jsx) | Collapsible map legend, risk badges, loading skeletons, and friendly error/warning banners. |

---

## 5. API Contract

### `GET /api/health/`
Returns `200 OK`:
```json
{ "status": "ok" }
```

### `GET /api/geocode/?q=<query>`
- `q` must be at least 2 characters (`400` `validation_error` otherwise).
- Returns up to 5 US places:
```json
{
  "results": [
    { "label": "Chicago, Illinois, United States", "lat": 41.8781, "lng": -87.6298 }
  ]
}
```

### `POST /api/analyze/`
**Request:**
```json
{
  "origin": { "lat": 41.881953, "lng": -87.632362, "label": "Chicago, IL" },
  "destination": { "lat": 39.741681, "lng": -104.986109, "label": "Denver, CO" },
  "departure_time": "2026-12-06T14:00:00+00:00",
  "load_lb": 42000,
  "interval_miles": 25
}
```

**Response (`200 OK`):**
```json
{
  "provider": "mapbox",
  "routes_returned": 3,
  "recommended_route_id": "route-1",
  "explanation": "via I 80, I 76 West is both the fastest and safest route (0 severe mi, 0 high mi).",
  "warnings": [],
  "routes": [
    {
      "id": "route-1",
      "summary": "via I 80, I 76 West",
      "source": "provider_alternative",
      "eta_method": "annotations",
      "distance_mi": 1003.06,
      "duration_min": 884.3,
      "arrival_time": "2026-12-07T04:44:18+00:00",
      "geometry": {
        "type": "LineString",
        "coordinates": [[-87.632362, 41.881953], [-96.315142, 41.005715], [-104.986109, 39.741681]]
      },
      "metrics": {
        "low_miles": 978.06,
        "moderate_miles": 25.0,
        "high_miles": 0.0,
        "severe_miles": 0.0,
        "no_travel_miles": 0.0,
        "unknown_miles": 0.0,
        "weather_coverage_pct": 100.0,
        "avg_risk": 1.02,
        "worst_level": "moderate"
      },
      "checkpoints": [
        {
          "mile": 0.0,
          "lat": 41.88195,
          "lng": -87.63236,
          "eta": "2026-12-06T14:00:00+00:00",
          "owned_miles": 12.5,
          "weather": {
            "wind_mph": 6.1,
            "gust_mph": 9.8,
            "rain_in_hr": 0.028,
            "snow_in_hr": 0.0
          },
          "risk": {
            "level": "low",
            "score": 1,
            "reason": "All weather conditions are low risk"
          },
          "forecast_extrapolated": false,
          "weather_unavailable": false
        }
      ],
      "rank": 1,
      "recommended": true
    }
  ],
  "meta": {
    "wasted_via_calls": 3,
    "timings_ms": {
      "routing": 412.5,
      "sampling": 8.2,
      "weather": 1240.1,
      "classify": 14.3,
      "total": 1675.1
    }
  }
}
```
When weather is unavailable for a checkpoint, `weather` is `null`, `weather_unavailable` is `true`, and `risk` is `{"level": null, "score": null, "reason": "Weather data unavailable"}`.

### `POST /api/heatmap/`
**Request (`<= 300 KB`, `1–3` routes, `2–2000` `[lng, lat]` pairs per route, `load_lb` in `0–80,000`):**
```json
{
  "routes": [
    { "id": "route-1", "coordinates": [[-87.6324, 41.882], [-104.9861, 39.7417]] }
  ],
  "load_lb": 42000
}
```

**Response (`200 OK`):**
```json
{
  "start_time": "2026-12-05T08:00:00+00:00",
  "hours": 49,
  "points": [
    {
      "lat": 41.878,
      "lng": -87.63,
      "intensity": [0.05],
      "level": ["low"]
    }
  ],
  "unavailable_points": 0,
  "meta": {
    "timings_ms": { "corridor": 9.5, "weather": 2201.6, "classify": 78.2, "total": 2289.5 },
    "point_count": 119
  }
}
```
(`intensity` and `level` contain 49 entries per point; entries are `null` when weather is unavailable.)

**Error format (`custom_exception_handler`):**
All 4xx/5xx API errors return `{"error": "<code_string>", "detail": ...}` (`400` `validation_error`, `413` `payload_too_large`, `429`/`502`/`504` `routing_error` or `geocoding_error`, `500` `internal_error`).

---

## 6. Key Algorithms

### Risk Classification & Load Rules (`risk.py`)
Base thresholds are **lower-bound inclusive**, except the `Severe` upper boundary for rain (`1.00 in/hr`) and snow (`3.0 in/hr`), which remain `Severe` and only cross into `No Travel` when strictly greater (`> 1.00` and `> 3.0`):

| Level | Score | Sustained Wind (mph) | Rain (`rain + showers`, in/hr) | Snow (`snowfall`, in/hr) |
|---|---|---|---|---|
| `low` | 1 | `< 25` | `< 0.10` | `< 0.5` |
| `moderate` | 2 | `[25, 35)` | `[0.10, 0.25)` | `[0.5, 1.0)` |
| `high` | 3 | `[35, 45)` | `[0.25, 0.50)` | `[1.0, 2.0)` |
| `severe` | 4 | `[45, 55)` | `[0.50, 1.00]` | `[2.0, 3.0]` |
| `no_travel` | 5 | `>= 55` | `> 1.00` | `> 3.0` |

Load escalation applies to sustained wind (`wind_speed_10m`) only and never downgrades risk:
- `45 <= wind_mph < 55` and `load_lb > 30,000` → wind escalated to `no_travel`.
- `35 <= wind_mph < 45` and `load_lb > 40,000` → wind escalated to `severe`.
- Final checkpoint level = `max(wind_final, rain_level, snow_level)` using `LEVELS` order.

### Checkpoint Sampling & Owned Miles (`sampling.py` + `geo.py`)
- Checkpoints are generated at `0.0`, `interval_miles`, `2 * interval_miles`, ..., and `total_miles` (skipping the final interval step if within `DESTINATION_EPSILON_MILES = 0.01` of `total_miles` to avoid duplicate end points).
- `interpolate_point_at_mile` uses `bisect_right` on `cumulative_miles` and linearly interpolates `(lat, lng, seconds)` from `cumulative_seconds` (derived from provider `duration` annotations when available, or proportional distance otherwise).
- Each checkpoint's `owned_miles` spans from the midpoint with the previous checkpoint (or `0.0` at start) to the midpoint with the next checkpoint (or `total_miles` at destination).

### ETA-Based Forecast Hour Selection (`weather.py`)
- Open-Meteo returns hourly UTC timestamps starting at `hourly_times[0]`.
- `select_hour_index(eta_utc, hourly_times)` computes `delta_hours = (eta_utc - first_time) / 3600` and picks `floor(delta_hours + 0.5)`, which rounds `.5` ties (`14:30`) up to the next hour (`15:00`).
- ETAs before the first hour clamp to index `0` (`forecast_extrapolated = false`); ETAs past the last available hour clamp to `len(hourly_times) - 1` with `forecast_extrapolated = true`.

### Route Ranking Key (`recommend.py`)
Routes are sorted ascending by:
```python
(
    round(no_travel_miles, 2),
    round(severe_miles, 2),
    round(high_miles, 2),
    round(avg_risk, 2),       # 99.0 fallback if all miles are unknown
    round(duration_min, 2),
)
```
`avg_risk` is the `owned_miles`-weighted mean of `score` (`1–5`) over checkpoints with known weather. Checkpoints with `weather_unavailable=True` are accumulated into `unknown_miles` and never treated as `Low`.

### 3-Route Generation (`routing.py`)
- `ensure_three_routes_parallel` runs `provider.get_routes` and **Wave 1** via-point requests concurrently (`line_offset_via_points(..., wave=1)` perpendicular to the straight origin→destination line, offset `8%` of chord length clamped to `25–120` miles: `50%` on both sides and `35%` on one side) within a `10.0 s` hard budget.
- If the primary request returns 3 routes, pending via-futures are cancelled immediately.
- If fewer than 3 routes exist after Wave 1, **Wave 2** (`65%` both sides + `35%` other side) runs within the remaining budget.
- Candidate filtering rejects routes with `distance_mi > 1.35 * fastest_dist`, `backtracking_fraction > 0.10`, snapped via-point `> 30.0 mi` from requested, or directional `route_overlap_ratio > 0.80`, then greedily selects shortest-first up to 3 routes.

### Heatmap Grid (`heatmap.py` + `heatmapHelpers.js`)
- `generate_corridor_points` samples points along each route center plus `±12 mi` perpendicular offsets, stepping up `SPACING_LADDER_MI` (`25, 35, 50, 75, 100, 150, 200, 300, 500` mi) until deduplicated points (`3` decimal places) are `<= 150`.
- `_classify_point_window` slices `HOURS_WINDOW = 49` consecutive hours starting at the current UTC hour and maps each hour's `classify()` level to `INTENSITY_BY_LEVEL` (`low: 0.05`, `moderate: 0.30`, `high: 0.55`, `severe: 0.80`, `no_travel: 1.0`, or `null` if unavailable).
- On the client, `reduceToMaxPerCell(latLngs, 0.25)` keeps only the highest-intensity point per `0.25° × 0.25°` cell before passing points to `leaflet.heat` (`max: 1.8`, `blur: 18`), preventing additive blending from turning adjacent `Moderate` points red.

---

## 7. Design Decisions & Trade-Offs

- **Mapbox Directions v5 vs. OpenRouteService:** OpenRouteService's public API restricts alternative-route generation to trips under ~100 km, which fails for US interstate corridors. Mapbox Directions v5 supports long-haul alternatives and per-segment `duration`/`distance` annotations; OSRM is retained as a no-token fallback.
- **Parallel Wave 1 Via-Point Routing:** Launching Wave 1 via-candidates at `t=0` alongside the primary request avoids sequential round-trips when Mapbox returns `< 3` alternatives, trading a few extra Mapbox calls (`wasted_via_calls` in `meta`) for lower tail latency.
- **Stateless Heatmap (`POST /api/heatmap/`):** Sending downsampled route coordinates (`<= 600` pts/route) avoids server-side session storage or a database while keeping Render free-tier memory minimal.
- **Client-Side 48h Slider:** Fetching all 49 hours once lets the user scrub `0–48h` smoothly via `requestAnimationFrame` with zero extra API calls.
- **Optional Cloudflare Worker Weather Proxy:** Shared free-tier hosting IPs (e.g., Render) can receive HTTP 429 rate limits from Open-Meteo. `weather.py` supports `OPEN_METEO_BASE_URL` and `OPEN_METEO_PROXY_KEY` to route through `infra/cloudflare-worker/worker.js`, which adds edge caching (`900 s`).
- **In-Memory Caching (`LocMemCache`):** Geocoding/routing (`10 min`) and weather (`30 min`) caches cut repeat-trip latency without requiring Redis.

---

## 8. Performance Notes

Measured figures from development reference runs and production Manual QA (`README.md`):
- **Development reference (Chicago → Denver, local):** Cold analysis `~5.9–6.7 s` (routing `~3.3 s`, weather `~2.3–2.9 s`); warm cache hit `~0.1 s`; trips requiring Wave 2 `~8 s`; response payload `~45–50 KB`.
- **Production cold start (Render free tier idle > 20 min, QA-11):** First `GET /api/health/` took `36.16 s` (warm-up banner appeared after `~4 s` and cleared on response), followed by `POST /api/analyze/` in `4.45 s` and `POST /api/heatmap/` in `1.32 s`.
- **Client map rendering (QA-07):** `51.6 fps` measured in Chrome Frame Rendering Stats (`390×844` emulation) at `10 mi` checkpoint interval during pan, zoom, and slider scrubbing.
- **Geometry simplification:** Backend caps returned route polylines at `<= 1,500` points via Douglas-Peucker; frontend caps heatmap request polylines at `<= 600` points per route.

---

## 9. Testing Strategy

- **Backend (`pytest -q`):** `130` tests across 10 files (`test_risk.py`, `test_sampling.py`, `test_geo.py`, `test_routing.py`, `test_geocoding.py`, `test_weather.py`, `test_recommend.py`, `test_heatmap.py`, `test_api.py`, `test_health.py`). External HTTP calls are mocked deterministically with `responses`; routing thread executors are tracked and joined in test fixtures.
- **Frontend (`npm run test`):** `43` Vitest tests across 8 files (`riskColors.test.js`, `geocodeCache.test.js`, `client.test.js`, `mapHelpers.test.js`, `heatmapController.test.js`, `format.test.js`, `heatmapHelpers.test.js`, `warmup.test.js`).
- **CI (`.github/workflows/ci.yml`):** Runs `pytest -q` (Python 3.12) and `npm test` + `npm run build` (Node 20) on every push and pull request to `master`.
- **Manual QA:** End-to-end verification against the deployed Netlify + Render stack across 11 scenarios (`QA-01` through `QA-11`) on Chrome desktop, Chrome DevTools `390×844` emulation, and a real Android phone.

---

## 10. Deployment Topology

- **Frontend:** Static Vite build hosted on **Netlify** (`frontend/netlify.toml`), communicating with the backend via `VITE_API_BASE_URL`.
- **Backend:** Django + Gunicorn web service on **Render** (`backend/render.yaml`), stateless with `LocMemCache` and environment variables (`MAPBOX_TOKEN`, `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, optional `OPEN_METEO_BASE_URL` / `OPEN_METEO_PROXY_KEY`).
- **Weather Proxy (optional):** **Cloudflare Worker** (`infra/cloudflare-worker/worker.js`) validating `X-Proxy-Key` and caching `/v1/forecast` responses for `900 s` at the edge.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for full deployment instructions.

---

## 11. Known Limitations

- **Car driving profile:** Mapbox Directions uses `driving`, not a commercial truck profile (bridge clearances, hazmat, weight limits, and truck speed limits are not modeled).
- **Single-corridor overlap:** On constrained corridors (e.g., Boise → Salt Lake City), generated via-routes can still share `~75–78%` of the primary path.
- **Parallel via-call quota:** Wave 1 via-requests are issued at `t=0` even if the primary request returns 3 routes.
- **Strict lexicographical ranking:** Small `avg_risk` differences can outweigh large duration differences when `no_travel_miles`, `severe_miles`, and `high_miles` are tied.
- **Device timezone:** Departure time uses the user's browser timezone rather than the origin city's local timezone.
- **Weather & free hosting limits:** Open-Meteo has `~10 km` grid resolution and rate limits; Render free tier sleeps after inactivity (`~36 s` cold start observed).
- **Browser coverage:** Manual QA tested Chrome (desktop, `390×844` emulation, one Android phone); Safari and Firefox were not tested.
