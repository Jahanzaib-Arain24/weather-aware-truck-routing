# Spotter Weather-Aware Truck Routing

A weather-aware route planning web application for US commercial trucking. Given an origin, destination, departure time, truck load weight, and checkpoint interval, the system evaluates up to three candidate routes using ETA-matched hourly weather forecasts, applies load-sensitive wind and precipitation risk rules, recommends the safest route, and visualizes a 48-hour corridor weather risk heatmap on an interactive map.

- **Live App:** https://weather-aware-truck-routing-app.netlify.app/
- **Backend API:** https://weather-aware-truck-api.onrender.com (Health: `/api/health/`)
- **Walkthrough Video (Loom):** `TODO: add Loom link`

![Recommended route and 48h heatmap](docs/screenshot-results.jpg)

---

## Screenshots

- **Recommended Route & 48h Heatmap:** [docs/screenshot-results.jpg](docs/screenshot-results.jpg)
- **Alternative Route #2 Through Weather Hotspot:** ![Alternative route #2 with checkpoints and heatmap hotspot](docs/screenshot-route2.jpg)
- **Ranked Route Cards (#1–#3 Comparison):** ![Ranked route cards comparison and route #3](docs/screenshot-cards.jpg)

---

## Features

- **US Geocoding & Autocomplete:** Keyboard-accessible origin and destination search powered by Mapbox Geocoding v6 (with Nominatim fallback), restricted to US locations.
- **Up to 3 Candidate Routes:** Fetches primary and alternative routes via Mapbox Directions v5 (or OSRM fallback) and generates geometrically filtered waypoint alternatives when the provider returns fewer than three routes.
- **ETA-Based Weather Sampling:** Samples checkpoints along each route at mile 0, every `10`, `25`, or `50` miles, and the destination, matching each checkpoint to the hourly forecast nearest its estimated arrival time (UTC).
- **Load-Aware Risk Engine:** Classifies sustained wind, rain, and snowfall into five risk levels (`Low`, `Moderate`, `High`, `Severe`, `No Travel`) plus an explicit `Unknown` state when upstream weather data is unavailable, escalating wind severity for heavy loads (>30,000 lb and >40,000 lb).
- **Safety-First Route Recommendation:** Ranks routes by `No Travel` miles, `Severe` miles, `High` miles, mile-weighted average risk score, and travel duration, with a deterministic plain-English explanation.
- **Interactive Route Map:** Displays all routes with distinct colors, wide click targets, a collapsible risk legend, and clickable checkpoints showing ETA, weather metrics, and risk drivers.
- **48-Hour Corridor Weather Heatmap:** Lazy-loaded, stateless corridor risk grid with a 0–48 hour time slider using smooth client-side scrubbing and local timestamp labels.

---

## Architecture & Folder Structure

The backend is a stateless Django 5 + Django REST Framework API with pure, framework-independent business logic under `backend/trucking/services/` and thin API views under `backend/trucking/api/`. The frontend is a React 18 + Vite + Tailwind CSS single-page app using `react-leaflet` and `leaflet.heat`.

```text
├── README.md
├── docs/
│   └── DEPLOYMENT.md                 # Render + Netlify deployment steps & checklist
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── render.yaml                   # Render web service blueprint
│   ├── .env.example
│   ├── config/                       # Django settings, root URLs, WSGI
│   └── trucking/
│       ├── api/                      # Thin views, serializers, exception handler, URLs
│       ├── management/commands/      # Live API smoke checks (check_routes, check_weather, ...)
│       ├── services/
│       │   ├── risk.py               # Pure weather + load risk classifier
│       │   ├── geo.py                # Haversine, interpolation, Douglas-Peucker, overlap
│       │   ├── sampling.py           # Checkpoint sampling, ETA & owned_miles
│       │   ├── routing.py            # Mapbox/OSRM providers + parallel 3-route generation
│       │   ├── geocoding.py          # Mapbox v6 / Nominatim autocomplete
│       │   ├── weather.py            # Open-Meteo batching, parallel fetch, 30-min cache
│       │   ├── recommend.py          # Mile-weighted metrics, ranking, explanation
│       │   ├── heatmap.py            # Corridor grid sampling + 49-hour risk matrix
│       │   └── analyze.py            # End-to-end analysis pipeline
│       └── tests/                    # 130 pytest tests across 10 test files
└── frontend/
    ├── package.json
    ├── netlify.toml                  # Netlify build & SPA redirect config
    ├── vite.config.js
    ├── .env.example
    ├── public/favicon.svg
    └── src/
        ├── api/                      # fetch client (60 s timeout) + sample-response.json
        ├── hooks/                    # useAnalyze, useHeatmap
        ├── lib/                      # riskColors, format, mapHelpers, heatmapHelpers, tests
        └── components/               # SearchForm, RouteList, RouteCard, MapView, HeatmapLayer, TimeSlider, ...
```

---

## Risk Engine

All risk classification lives in `backend/trucking/services/risk.py`.

### Base Weather Thresholds (Lower-Bound Inclusive)

| Risk Level | Sustained Wind (mph) | Rain (`rain + showers`, in/hr) | Snow (`snowfall`, in/hr) |
|---|---|---|---|
| **Low** (score 1) | `< 25` | `< 0.10` | `< 0.5` |
| **Moderate** (score 2) | `[25, 35)` | `[0.10, 0.25)` | `[0.5, 1.0)` |
| **High** (score 3) | `[35, 45)` | `[0.25, 0.50)` | `[1.0, 2.0)` |
| **Severe** (score 4) | `[45, 55)` | `[0.50, 1.00]` | `[2.0, 3.0]` |
| **No Travel** (score 5) | `>= 55` | `> 1.00` | `> 3.0` |

### Load Rules

- **Wind >= 55 mph:** `No Travel` for any load weight.
- **Wind 45–54 mph (`[45, 55)`) AND load > 30,000 lb:** escalated to `No Travel`.
- **Wind 35–44 mph (`[35, 45)`) AND load > 40,000 lb:** escalated to `Severe`.

Load rules only escalate wind risk; they never downgrade it. The final checkpoint risk is the **worst** level across wind, rain, and snow after load rules are applied.

### Design Assumptions (A1–A12)

| # | Topic | Implementation |
|---|---|---|
| **A1** | Range boundaries | Lower-bound inclusive; `1.00` in/hr rain and `3.0` in/hr snow are `Severe`, strictly above is `No Travel`. |
| **A2** | Combining conditions | Checkpoint risk = worst of wind, rain, snow after load rules. |
| **A3** | Wind measure | Uses sustained `wind_speed_10m` (mph) for classification; `wind_gusts_10m` is returned for display only. |
| **A4** | Precipitation | Rain = `rain + showers` (in/hr); Snow = `snowfall` (in/hr) via Open-Meteo US units. |
| **A5** | Segment ownership | Checkpoints at mile `0`, every `interval` miles, and destination (0.01 mi epsilon prevents duplicate end); each checkpoint owns half the gap before it to half the gap after it, clipped to `[0, total_miles]`. |
| **A6** | Numeric score | `Low=1`, `Moderate=2`, `High=3`, `Severe=4`, `No Travel=5`; `avg_risk` is the mile-weighted mean over known-weather miles. |
| **A7** | Ranking key | Ascending `(no_travel_miles, severe_miles, high_miles, avg_risk, duration_min)`. If all routes have `No Travel` miles, a "Do not travel on any route at this time" warning is shown. |
| **A8** | Interval | User selects `10`, `25` (default), or `50` miles. |
| **A9** | Region | US trips only (`country=us` geocoding, mph / in/hr / lb). |
| **A10** | ETA matching | Cumulative route duration (`cumulative_seconds`) determines checkpoint ETA; weather uses the nearest UTC hour (`14:30` rounds up). Beyond the forecast horizon, the last hour is used with `forecast_extrapolated=true`. |
| **A11** | Routing profile | Uses provider's standard `driving` profile (not truck-specific). |
| **A12** | Heatmap time base | 49-hour slice (`0` to `+48h`) from the current UTC hour, labeled in the user's device local timezone. |

---

## Recommendation Ranking

`backend/trucking/services/recommend.py` ranks routes using the ascending tuple (with mile metrics rounded to 2 decimal places for stability):

```python
(no_travel_miles, severe_miles, high_miles, avg_risk, duration_min)
```

- Any route with `no_travel_miles > 0` always ranks below any route with `0` `No Travel` miles.
- When weather is unavailable for a checkpoint, its `owned_miles` go into `unknown_miles` (never silently treated as `Low`) and `avg_risk` is computed over known miles (`99.0` fallback if all miles are unknown).

**Example:**
- **Route A:** `0` No Travel mi, `0` Severe mi, `25` High mi, `avg_risk = 1.40`, `840` min
- **Route B:** `0` No Travel mi, `0` Severe mi, `0` High mi, `avg_risk = 1.65`, `910` min

Route B is recommended because `0` High miles beats `25` High miles, even though Route A is 70 minutes faster and has a lower overall `avg_risk`.

---

## ETA-Based Weather Sampling

1. `sampling.py` places checkpoints along the full-resolution route polyline at `0, interval, 2*interval, ..., total_miles`.
2. Each checkpoint's ETA is `departure_utc + cumulative_seconds`, interpolated from the routing provider's per-segment duration annotations (falling back to proportional duration if annotations are absent).
3. `analyze.py` collects checkpoints across all candidate routes and runs **one** batched `attach_weather` call.
4. `weather.py` snaps each checkpoint's ETA to the nearest UTC forecast hour (`>= 30` min rounds up) and attaches wind, gusts, rain, snow, `forecast_extrapolated`, and `weather_unavailable` flags.

---

## External APIs & Design Choices

- **Mapbox Directions API v5 & Geocoding API v6 (Primary):** Provides US-scoped autocomplete, `alternatives=true`, and per-segment `duration` / `distance` annotations needed for accurate checkpoint ETAs.
- **OSRM Public Demo Server (Fallback):** Used automatically via the shared `RoutingProvider` interface if `MAPBOX_TOKEN` is unset (best-effort fallback).
- **Nominatim (Geocoding Fallback):** Used with a custom `User-Agent` if `MAPBOX_TOKEN` is unset.
- **Why OpenRouteService was NOT used:** OpenRouteService's public API restricts alternative-route generation to trips under ~100 km, making it unsuitable for long-haul US trucking corridors.
- **Open-Meteo Forecast API:** Free, no API key required, supports up to 50+ coordinates per batched request with hourly `wind_speed_10m`, `wind_gusts_10m`, `rain`, `showers`, and `snowfall` in US units.
- **OpenStreetMap Tiles:** Rendered in Leaflet with standard OSM attribution.

---

## Performance Decisions

- **Batched & Parallel Weather Fetching:** `weather.py` deduplicates rounded coordinates, splits them into batches of `<= 50` locations, and fetches batches in parallel via `ThreadPoolExecutor`.
- **Parallel Route Generation:** `ensure_three_routes_parallel` dispatches the primary request and Wave 1 perpendicular-offset via-candidates concurrently (with a 10 s stage budget and early exit), only running Wave 2 if fewer than 3 valid routes are found.
- **Layered In-Memory Caching (`LocMemCache`):**
  - Geocoding & routing responses cached for **10 minutes** (coordinates rounded to 4 decimal places).
  - Full hourly weather series cached per rounded location for **30 minutes** (re-fetched if the cached horizon does not cover the requested ETA).
- **Polyline Simplification:** Route geometries are kept at full resolution for accurate sampling/ETA, then simplified with iterative Douglas-Peucker to `<= 1,500` points before sending JSON to the client.
- **Stateless Heatmap & Smooth Client Slider:** `POST /api/heatmap/` samples the corridor once (`<= 150` points) and returns a 49-hour matrix (`intensity` + `level` arrays). Scrubbing the 0–48 h slider updates the `leaflet.heat` layer purely on the client (`requestAnimationFrame`-throttled) with zero extra network calls.
- **Max-Per-Cell Grid Reduction:** `reduceToMaxPerCell` (`0.25°` grid) aggregates overlapping heatmap points by taking the maximum intensity per cell rather than summing them, preventing multiple `Moderate` points from visually saturating into `No Travel` red.

---

## Local Setup

### Prerequisites
- Python 3.12+
- Node.js 20+
- A Mapbox token (`MAPBOX_TOKEN`) — optional if using OSRM/Nominatim fallback, recommended for full reliability.

### 1. Backend

```bash
cd backend
python -m venv venv
# Windows:
.\venv\Scripts\activate
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env and set MAPBOX_TOKEN=<your_token>
```

Environment variables (`backend/.env`):
- `MAPBOX_TOKEN` — Mapbox API token
- `DJANGO_SECRET_KEY` — Django secret key (required when `DEBUG=False`)
- `DEBUG` — `True` for local dev, `False` in production
- `ALLOWED_HOSTS` — comma-separated hostnames (e.g. `localhost,127.0.0.1`)
- `CORS_ALLOWED_ORIGINS` — comma-separated frontend origins (e.g. `http://localhost:5173`)
- `OPEN_METEO_BASE_URL` *(optional)* — custom Open-Meteo endpoint URL
- `OPEN_METEO_PROXY_KEY` *(optional)* — shared key for the Open-Meteo proxy
  Used to route weather requests through a proxy, e.g. the Cloudflare Worker in infra/cloudflare-worker, when the shared hosting IP is rate limited by Open-Meteo.

Run the dev server (run without `--noreload` so route/code changes reload cleanly):

```bash
python manage.py runserver
```

Run backend tests:

```bash
pytest -q
```

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env
# frontend/.env defaults to VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

Run frontend tests and production build:

```bash
npm run test
npm run build
```

---

## Testing Summary

- **Backend (`pytest -q`):** **130 tests passing** across 10 test files (`test_risk.py`, `test_sampling.py`, `test_geo.py`, `test_routing.py`, `test_geocoding.py`, `test_weather.py`, `test_recommend.py`, `test_heatmap.py`, `test_api.py`, `test_health.py`). External HTTP calls are mocked deterministically with `responses`.
- **Frontend (`npm run test`):** **43 Vitest tests passing** across 8 test files (`riskColors.test.js`, `geocodeCache.test.js`, `client.test.js`, `mapHelpers.test.js`, `heatmapController.test.js`, `format.test.js`, `heatmapHelpers.test.js`, `warmup.test.js`).

### Manual QA log

Environment: The author tested the production deploy (Netlify + Render) on a Windows laptop in Chrome, Chrome DevTools device emulation (iPhone 12 Pro, 390x844), and a real Android phone (Dec 2026).

| ID | Area | Scenario | Expected | Result |
|---|---|---|---|---|
| QA-01 | Core flow | Chicago to Denver, 42,000 lb, 25 mi interval | 3 routes, Recommended badge, explanation, weather for every checkpoint (no "Unknown") | Pass |
| QA-02 | Second trip | Saint Paul to Tulsa | 3 routes with weather | Pass |
| QA-03 | Map | Checkpoints of all routes, route hover tooltip, checkpoint popup | Selected route full-size, others dimmed; popup shows ETA, wind, rain, snow, and reason | Pass |
| QA-04 | Selection sync | Click a route line or a route card | Selects the same route | Pass |
| QA-05 | Heatmap | Move 0–48 h slider | Moves without any new network request; default position is the departure hour | Pass |
| QA-06 | Validation | Same origin and destination, place not picked from the list, past departure, departure more than 7 days ahead, load 90,000 lb | Clear inline errors | Pass |
| QA-07 | Performance | 10 mi interval, pan/zoom/slider | 51.6 fps (Chrome Frame Rendering Stats, 390x844 emulation) | Pass |
| QA-08 | Accessibility | Tab navigation and slider arrow keys | Tab shows a focus ring on controls, slider works with arrow keys | Pass |
| QA-09 | Responsive | 390x844 emulation and a real Android phone | Form, cards, map, slider, legend, and attribution all visible | Pass |
| QA-10 | Console | Check browser console during usage | No errors except the known third-party `leaflet.heat` `willReadFrequently` warning | Pass |
| QA-11 | Cold start | Free Render instance idle for 20+ min | First health request took 36.16 s, warm-up banner appeared after ~4 s and cleared when the server woke, then analyze took 4.45 s and heatmap 1.32 s | Pass |

### Defects found and fixed during QA

| # | Defect | Root cause | Fix |
|---|---|---|---|
| 1 | Only 2 routes returned by Mapbox for some trips | Provider returns fewer alternatives than requested | Extra routes generated via waypoints with distance, overlap, and backtracking filters |
| 2 | Flaky routing tests | Worker threads leaking into later mocked tests after early exit | Executors tracked and joined in a fixture; assertions aligned with the parallel design |
| 3 | Map lines and checkpoints were not clickable | Separate canvas per pane captured mouse events | SVG renderer and explicit pane z-order |
| 4 | Heatmap showed red for Moderate risk | `leaflet.heat` sums intensities of nearby points | One max-intensity point per grid cell before drawing |
| 5 | Console error `Cannot read properties of null (reading 'getSize')` | `leaflet.heat` redraw firing after the layer was removed | Guarded redraw and cleanup |
| 6 | Heatmap returned 404 on a local run | Backend ran with a stale process and `--noreload` so the new endpoint was not loaded | Restart; documented in README |
| 7 | Production weather missing (all checkpoints "Unknown") | Open-Meteo returned HTTP 429 for the shared Render IP | Optional Cloudflare Worker proxy with a shared key and edge cache, plus explicit warnings; the app correctly marked weather as unknown instead of silently showing Low |
| 8 | Mobile polish: duplicate "via" in the route tooltip, a black focus rectangle after clicking a route, and legend overlapping the map attribution on phones | Tooltip formatting, focus outline on click, and mobile legend layout | Fixed in tooltip formatting, `focus-visible` CSS, and mobile layout |

---

## Known Limitations & Future Improvements

### Known Limitations
- **Car Driving Profile:** Mapbox Directions uses the `driving` profile rather than a commercial truck profile (bridge heights, hazmat, weight restrictions, and truck speed limits are not modeled).
- **Synthetic Alternative Routes & Corridor Overlap:** When the routing provider returns fewer than 3 alternatives, extra routes are generated via perpendicular waypoint offsets (`source: "generated_via"`). On single-highway corridors (e.g., Boise → Salt Lake City), the 3 routes can still share ~75–78% of their path.
- **Parallel Quota Trade-Off:** Because Wave 1 via-candidate requests launch in parallel with the primary request to keep latency low, those via-calls are still issued even when the primary request already returns 3 routes.
- **Strict Lexicographical Ranking:** A small difference in `avg_risk` can outweigh a large travel-time difference (e.g., 2+ hours) when `no_travel_miles`, `severe_miles`, and `high_miles` are tied.
- **Device Timezone:** Departure time uses the browser's device timezone rather than the origin city's local timezone.
- **Forecast Resolution & Free-Tier Limits:** Open-Meteo provides ~10 km grid resolution and is subject to public API rate limits; free Open-Meteo endpoints can rate-limit shared hosting IPs (e.g. Render), so an optional Cloudflare Worker proxy (`infra/cloudflare-worker/`) is provided.
- **Render Free Tier Sleep:** Free Render web services spin down after inactivity, causing a cold-start delay on the first request.
- Free hosting sleeps when idle; the app sends a warm-up request on load.
- **Browser Coverage:** Manual QA covered Chrome (desktop, device emulation, and one Android phone); Safari and Firefox were not tested.

### Future Improvements
- Integrate a dedicated commercial truck routing profile (height/weight/hazmat constraints).
- Convert departure time input to the origin location's local timezone.
- Suggest optimal departure time windows when a trip encounters `Severe` or `No Travel` conditions.
- Add a configurable or time-aware tolerance for `avg_risk` vs. `duration_min` trade-offs.

---

## Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for step-by-step Render (backend) and Netlify (frontend) deployment instructions and the live verification checklist.

---

## Data sources and attribution

- **Weather data:** [Open-Meteo](https://open-meteo.com/) (hourly forecast API)
- **Map tiles:** [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
- **Routing and geocoding:** [Mapbox](https://www.mapbox.com/) (Directions v5 and Geocoding v6, with OSRM/Nominatim fallbacks)

---

## AI-Assisted Development

This project was built with assistance from **Antigravity** (AI coding assistant). All architecture decisions, risk rules, code changes, and test suites were reviewed, verified, and understood by the author.
