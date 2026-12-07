<div align="center">

# Spotter Weather-Aware Truck Routing

<p><i>"ETA-matched weather risk analysis, load-sensitive route recommendation, and 48-hour corridor heatmap for US commercial trucking."</i></p>

[![Live Demo](https://img.shields.io/badge/Live_Demo-Netlify-00C7B7?style=for-the-badge&logo=netlify&logoColor=white)](https://weather-aware-truck-routing-app.netlify.app/)
[![Walkthrough](https://img.shields.io/badge/Walkthrough-Loom-625DF5?style=for-the-badge&logo=loom&logoColor=white)](https://www.loom.com/share/c3b4cac126ba418a9e0092805c3a9fdb)
[![CI](https://github.com/Jahanzaib-Arain24/weather-aware-truck-routing/actions/workflows/ci.yml/badge.svg)](https://github.com/Jahanzaib-Arain24/weather-aware-truck-routing/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

</div>

---

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/Django-5-092E20?style=flat-square&logo=django&logoColor=white" alt="Django 5" />
  <img src="https://img.shields.io/badge/DRF-API-A30000?style=flat-square&logo=django&logoColor=white" alt="DRF API" />
  <img src="https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 18" />
  <img src="https://img.shields.io/badge/Vite-5-646CFF?style=flat-square&logo=vite&logoColor=white" alt="Vite 5" />
  <img src="https://img.shields.io/badge/Tailwind_CSS-3-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS 3" />
  <img src="https://img.shields.io/badge/Leaflet-Map-199900?style=flat-square&logo=leaflet&logoColor=white" alt="Leaflet" />
  <img src="https://img.shields.io/badge/Mapbox-Directions_%26_Geocoding-000000?style=flat-square&logo=mapbox&logoColor=white" alt="Mapbox" />
  <img src="https://img.shields.io/badge/Open--Meteo-Forecast_API-FF6B00?style=flat-square" alt="Open-Meteo" />
</p>

> Given a US origin, destination, departure time, truck load weight, and checkpoint interval, the application evaluates up to three candidate routes using hourly weather forecasts matched to each checkpoint's estimated arrival time (ETA), applies load-aware wind and precipitation rules, recommends the safest route, and overlays a stateless 48-hour corridor weather risk heatmap on an interactive map.

---

## 🔗 Live Links

| Resource | Link |
|---|---|
| **Live Web App (Netlify)** | https://weather-aware-truck-routing-app.netlify.app/ |
| **API Health Endpoint (Render)** | https://weather-aware-truck-api.onrender.com/api/health/ |
| **GitHub Repository** | https://github.com/Jahanzaib-Arain24/weather-aware-truck-routing |
| **Walkthrough, Part 1 (live demo, ~4.5 min)** | https://www.loom.com/share/c3b4cac126ba418a9e0092805c3a9fdb |
| **Walkthrough, Part 2 (code walkthrough, ~4.5 min)** | https://www.loom.com/share/1ea3cbf15e854f8fbc3fd6b898e949e3 |

> **Note:** Loom's free plan limits a recording to 5 minutes, so the walkthrough is split into two parts.

---

## 📑 Table of Contents

- [Overview & Engineering Principles](#-overview--engineering-principles)
- [Key Features](#-key-features)
- [Architecture](#-architecture)
- [Modules](#-modules)
- [Risk Rules & Ranking](#-risk-rules--ranking)
- [Technology Stack](#-technology-stack)
- [Screenshots](#-screenshots)
- [Device & Browser Coverage](#-device--browser-coverage)
- [Performance & Reliability](#-performance--reliability)
- [Testing](#-testing)
- [Directory Structure](#-directory-structure)
- [Getting Started](#-getting-started)
- [Deployment](#-deployment)
- [Known Limitations & Future Improvements](#-known-limitations--future-improvements)
- [AI-Assisted Development](#-ai-assisted-development)
- [Data Sources & Attribution](#-data-sources--attribution)
- [Contributing & License](#-contributing--license)

---

## 🧭 Overview & Engineering Principles

Long-haul routes cross changing weather systems hours after departure. Evaluating departure-time weather alone misses hazards that arrive mid-trip, and ignoring cargo weight understates crosswind risk for heavy trailers.

Three engineering principles guide the implementation:
- **Correctness first:** Pure, deterministic business logic in `backend/trucking/services/` covered by unit tests before integration. Route geometries stay full-resolution during ETA and checkpoint sampling and are simplified only before JSON serialization.
- **Explainable risk:** Every checkpoint reports its numeric score, risk level, weather values, and plain-English driver reason. Missing upstream weather is flagged explicitly as `Unknown` (`null` level) rather than silently treated as `Low`.
- **Resilience:** Parallel via-point routing with geometric filters when providers return fewer than three alternatives, bounded timeouts and retries, layered in-memory caching, and an optional Cloudflare Worker proxy when shared hosting IPs hit Open-Meteo rate limits.

---

## ✨ Key Features

- 🔎 **US Geocoding & Autocomplete:** Keyboard-accessible origin and destination search powered by Mapbox Geocoding v6 (with Nominatim fallback), scoped to `country=us`.
- 🛣️ **Up to 3 Candidate Routes:** Fetches primary and alternative routes via Mapbox Directions v5 (or OSRM fallback) and generates geometrically filtered perpendicular via-point alternatives when fewer than three routes are returned.
- ⏱️ **ETA-Matched Weather Sampling:** Samples checkpoints at mile `0`, every `10`, `25`, or `50` miles, and the destination, matching each checkpoint to the hourly UTC forecast nearest its estimated arrival time.
- 🌬️ **Load-Aware Risk Engine:** Classifies sustained wind, rain, and snowfall into `Low`, `Moderate`, `High`, `Severe`, and `No Travel` (plus explicit `Unknown` when unavailable), escalating wind severity for loads `> 30,000 lb` and `> 40,000 lb`.
- 🏆 **Safety-First Route Ranking:** Ranks routes by `No Travel` miles, `Severe` miles, `High` miles, mile-weighted average risk score, and duration, with a deterministic plain-English explanation.
- 🗺️ **Interactive Route Map:** Distinct route colors, wide invisible click targets, sticky hover tooltips, a collapsible risk legend, and clickable checkpoints displaying ETA, weather metrics, and risk drivers.
- 🔥 **48-Hour Corridor Weather Heatmap:** Lazy-loaded, stateless `0–48h` corridor risk grid with smooth `requestAnimationFrame`-throttled client-side scrubbing and local timezone labels.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    Client["React 18 + Vite + Leaflet (Netlify)"] -->|"GET /api/health/, /api/geocode/"| API["Django 5 + DRF API (Render)"]
    Client -->|"POST /api/analyze/"| API
    Client -->|"POST /api/heatmap/ (lazy)"| API

    subgraph Backend["backend/trucking/services/"]
        Routing["routing.py (Mapbox v5 / OSRM)"] --> Sampling["sampling.py (ETA + owned_miles)"]
        Sampling --> Weather["weather.py (batched <=50, 30m cache)"]
        Weather --> Risk["risk.py (classify + load rules)"]
        Risk --> Recommend["recommend.py (metrics + rank)"]
        Heatmap["heatmap.py (<=150 pts, 49h grid)"]
    end

    API --> Routing
    API --> Heatmap
    Routing --> Mapbox["Mapbox Directions & Geocoding"]
    Weather -->|"Optional OPEN_METEO_BASE_URL"| Proxy["Cloudflare Worker Proxy"]
    Proxy --> OpenMeteo["Open-Meteo Forecast API"]
    Heatmap --> Weather
```

For a deep-dive into API contracts, algorithms, design trade-offs, and deployment topology, see [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md).

---

## 🧩 Modules

### Backend (`backend/trucking/`)

| Module | Role |
|---|---|
| [`services/risk.py`](backend/trucking/services/risk.py) | Pure weather and load risk classifier (`classify`, `wind_level`, `rain_level`, `snow_level`). |
| [`services/geo.py`](backend/trucking/services/geo.py) | Haversine distance, polyline interpolation, iterative Douglas-Peucker simplification, via-point offsets, overlap, and backtracking. |
| [`services/sampling.py`](backend/trucking/services/sampling.py) | Checkpoint placement (`0`, `interval`, destination), `owned_miles`, and ETA interpolation. |
| [`services/routing.py`](backend/trucking/services/routing.py) | `MapboxProvider` / `OsrmProvider`, `ensure_three_routes_parallel` (Wave 1 & 2, 10 s budget), 10-min cache. |
| [`services/geocoding.py`](backend/trucking/services/geocoding.py) | US-only Mapbox Geocoding v6 with Nominatim fallback and 10-min SHA-256 cache. |
| [`services/weather.py`](backend/trucking/services/weather.py) | Open-Meteo batching (`<= 50` coords), parallel fetch, 30-min cache, nearest-hour ETA selection, optional proxy headers. |
| [`services/recommend.py`](backend/trucking/services/recommend.py) | Mile-weighted route metrics, 5-tuple ranking, and deterministic explanation builder. |
| [`services/analyze.py`](backend/trucking/services/analyze.py) | End-to-end `/api/analyze/` pipeline orchestrator and stage timing instrumentation. |
| [`services/heatmap.py`](backend/trucking/services/heatmap.py) | Stateless corridor sampling (`<= 150` pts) and 49-hour risk/intensity matrix. |
| [`api/views.py`](backend/trucking/api/views.py) | Thin DRF endpoints (`/api/health/`, `/api/geocode/`, `/api/analyze/`, `/api/heatmap/`). |
| [`api/serializers.py`](backend/trucking/api/serializers.py) | Request validation (`departure_time` window, `load_lb` 0–80,000, `interval_miles`, heatmap bounds). |
| [`api/exceptions.py`](backend/trucking/api/exceptions.py) | Consistent `{error, detail}` JSON error responses without leaking tracebacks. |

### Frontend (`frontend/src/`)

| Module | Role |
|---|---|
| [`App.jsx`](frontend/src/App.jsx) | Responsive layout (`380 px` sidebar + map on `lg+`), `selectedRouteId` sync, and backend warm-up banner. |
| [`api/client.js`](frontend/src/api/client.js) | Fetch client with `VITE_API_BASE_URL`, `AbortController`, and 60 s timeout. |
| [`hooks/useAnalyze.js`](frontend/src/hooks/useAnalyze.js) | Trip analysis state, request cancellation, loading stages, and retry handling. |
| [`hooks/useHeatmap.js`](frontend/src/hooks/useHeatmap.js) | Lazy `/api/heatmap/` fetch, visibility toggle, cancellation, and retry handling. |
| [`lib/riskColors.js`](frontend/src/lib/riskColors.js) | Shared color and label definitions for all 6 risk states (`low`..`no_travel`, `unknown`). |
| [`lib/heatmapHelpers.js`](frontend/src/lib/heatmapHelpers.js) | Coordinate downsampling, `reduceToMaxPerCell` (`0.25°` grid), `guardHeatLayerRedraw`, and local timestamp formatting. |
| [`lib/mapHelpers.js`](frontend/src/lib/mapHelpers.js) | Route colors, non-selected checkpoint thinning (`<= 60`), and map bounds helpers. |
| [`lib/format.js`](frontend/src/lib/format.js) | Distance, duration, ETA, and consecutive-duplicate road name collapsing. |
| [`components/SearchForm.jsx`](frontend/src/components/SearchForm.jsx) | Trip input form with inline validation and device timezone indicator. |
| [`components/PlaceAutocomplete.jsx`](frontend/src/components/PlaceAutocomplete.jsx) | Debounced, keyboard-accessible US place autocomplete. |
| [`components/RouteList.jsx`](frontend/src/components/RouteList.jsx) & [`RouteCard.jsx`](frontend/src/components/RouteCard.jsx) | Ranked route cards (`#1–#3`), recommendation badge, explanation, and risk-mile breakdown. |
| [`components/MapView.jsx`](frontend/src/components/MapView.jsx) & [`CheckpointMarker.jsx`](frontend/src/components/CheckpointMarker.jsx) | SVG-rendered Leaflet map with explicit pane z-order, wide hit targets, and memoized checkpoint popups. |
| [`components/HeatmapLayer.jsx`](frontend/src/components/HeatmapLayer.jsx) & [`TimeSlider.jsx`](frontend/src/components/TimeSlider.jsx) | `leaflet.heat` overlay and `requestAnimationFrame`-throttled `0–48h` scrubber. |
| [`components/MapLegend.jsx`](frontend/src/components/MapLegend.jsx), [`RiskBadge.jsx`](frontend/src/components/RiskBadge.jsx), [`Skeletons.jsx`](frontend/src/components/Skeletons.jsx), [`ErrorBanner.jsx`](frontend/src/components/ErrorBanner.jsx) | Collapsible legend, risk badges, loading skeletons, and error/warning banners. |

---

## ⚖️ Risk Rules & Ranking

All risk classification lives in [`backend/trucking/services/risk.py`](backend/trucking/services/risk.py).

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

### Key Boundary Decisions

- **A1 (Upper Severe bounds):** `1.00 in/hr` rain and `3.0 in/hr` snow are `Severe`; strictly above (`> 1.00` / `> 3.0`) is `No Travel`.
- **A3 (Sustained wind):** Classification uses `wind_speed_10m`; `wind_gusts_10m` is returned for display only.
- **A5 (Segment ownership):** Checkpoints sit at mile `0`, every `interval_miles` (`10`, `25`, or `50`), and the destination (`0.01 mi` epsilon prevents duplicate end points); each checkpoint owns half the gap before it to half the gap after it, clipped to `[0, total_miles]`.
- **A10 (ETA matching):** Cumulative route duration determines each checkpoint's UTC ETA, snapped to the nearest UTC forecast hour (`14:30` rounds up to `15:00`). Past the 7-day forecast horizon, the last hour is used with `forecast_extrapolated = true`.

### Recommendation Ranking Key

[`backend/trucking/services/recommend.py`](backend/trucking/services/recommend.py) sorts routes using the ascending tuple (with mile metrics rounded to 2 decimal places for float stability):

```python
(no_travel_miles, severe_miles, high_miles, avg_risk, duration_min)
```

- Any route with `no_travel_miles > 0` ranks below any route with `0` `No Travel` miles.
- Unavailable weather checkpoints go into `unknown_miles` (never silently treated as `Low`), and `avg_risk` is the `owned_miles`-weighted mean over known miles (`99.0` fallback if all miles are unknown).

**Example:**
- **Route A:** `0` No Travel mi, `0` Severe mi, `25` High mi, `avg_risk = 1.40`, `840` min
- **Route B:** `0` No Travel mi, `0` Severe mi, `0` High mi, `avg_risk = 1.65`, `910` min

Route B is recommended because `0` High miles beats `25` High miles, even though Route A is 70 minutes faster and has a lower overall `avg_risk`.

---

## 🛠️ Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Backend** | Python 3.12, Django 5, Django REST Framework | Stateless REST API and pure-Python service pipeline |
| **Frontend** | React 18, Vite, Tailwind CSS | Responsive SPA with `380 px` desktop sidebar + map layout |
| **Mapping** | `react-leaflet` v4, Leaflet, `leaflet.heat`, OpenStreetMap tiles | SVG-rendered route polylines, memoized markers, and 48h heatmap |
| **Routing & Geocoding** | Mapbox Directions v5 & Geocoding v6 (OSRM & Nominatim fallbacks) | US autocomplete, alternative routes, and segment duration annotations |
| **Weather** | Open-Meteo Forecast API + optional Cloudflare Worker proxy | Batched hourly wind, gusts, rain, showers, and snowfall in US units |
| **Testing & CI** | `pytest`, `responses`, Vitest, GitHub Actions | Automated backend/frontend test suites and production build checks |
| **Hosting** | Netlify (frontend), Render (backend) | Continuous deployment from `master` |

---

## 📸 Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <b>Recommended Route & 48h Heatmap</b><br/>
      <a href="docs/screenshot-results.jpg">
        <img src="docs/screenshot-results.jpg" width="100%" alt="Recommended route and 48h heatmap" />
      </a>
    </td>
    <td width="50%" align="center">
      <b>Alternative Route #2 Through Weather Hotspot</b><br/>
      <a href="docs/screenshot-route2.jpg">
        <img src="docs/screenshot-route2.jpg" width="100%" alt="Alternative route #2 through weather hotspot" />
      </a>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>Ranked Route Cards (#1–#3 Comparison)</b><br/>
      <a href="docs/screenshot-cards.jpg">
        <img src="docs/screenshot-cards.jpg" width="100%" alt="Ranked route cards comparison" />
      </a>
    </td>
    <td width="50%" align="center">
      <b>Route Tooltip & Heatmap Timeline</b><br/>
      <a href="docs/screenshot-tooltip.jpg">
        <img src="docs/screenshot-tooltip.jpg" width="100%" alt="Route tooltip and heatmap timeline" />
      </a>
    </td>
  </tr>
</table>

---

## 📱 Device & Browser Coverage

Manual QA was performed against the deployed production build (Netlify + Render):

| Category | Environment / Viewport | Notes | Status |
|---|---|---|---|
| **Desktop Browser** | Chrome (Windows) | Core flow, map interaction, tooltips, popups, validation, and cold start | Verified |
| **Mobile Emulation** | Chrome DevTools (iPhone 12 Pro, `390×844`) | Responsive layout, legend positioning, and `51.6 fps` frame stats at `10 mi` interval | Verified |
| **Physical Mobile** | Android phone (Chrome) | Real-device layout, route cards, map, slider, legend, and attribution visibility | Verified |
| **Other Browsers** | Safari, Firefox | Not included in manual QA runs | Untested |

---

## ⚡ Performance & Reliability

- **Batched & parallel weather fetching:** [`weather.py`](backend/trucking/services/weather.py) deduplicates coordinates (3 decimal places), batches up to `50` locations per request, and fetches chunks in parallel (`ThreadPoolExecutor`).
- **Layered in-memory caching (`LocMemCache`):** Geocoding and routing responses are cached for `10` minutes (4 decimal places); full hourly weather series are cached for `30` minutes and refetched if the cached horizon does not cover the requested ETA.
- **Geometry simplification:** Full-resolution coordinates are used for checkpoint sampling/ETA, then simplified with iterative Douglas-Peucker to `<= 1,500` points before serialization; heatmap requests downsample to `<= 600` points per route.
- **Smooth client-side heatmap scrubbing:** `POST /api/heatmap/` fetches the 49-hour matrix once; scrubbing the `0–48h` slider updates `leaflet.heat` via `requestAnimationFrame` with zero network requests. Measured **51.6 fps** in Chrome Frame Rendering Stats (`390×844` emulation) at `10 mi` interval.
- **Optional Cloudflare Worker weather proxy:** [`infra/cloudflare-worker/worker.js`](infra/cloudflare-worker/worker.js) forwards `/v1/forecast` with `X-Proxy-Key` and `900 s` edge caching to mitigate Open-Meteo `429` rate limits on shared hosting IPs.
- **Measured cold start (Render free tier idle > 20 min, QA-11):** First `GET /api/health/` took **36.16 s** (warm-up banner shown after `~4 s`), followed by `POST /api/analyze/` in **4.45 s** and `POST /api/heatmap/` in **1.32 s**.

---

## 🧪 Testing

- **Backend (`pytest -q`):** **130 tests passing** across 10 test files (`test_risk.py`, `test_sampling.py`, `test_geo.py`, `test_routing.py`, `test_geocoding.py`, `test_weather.py`, `test_recommend.py`, `test_heatmap.py`, `test_api.py`, `test_health.py`). External HTTP calls are mocked deterministically with `responses`.
- **Frontend (`npm run test`):** **43 Vitest tests passing** across 8 test files (`riskColors.test.js`, `geocodeCache.test.js`, `client.test.js`, `mapHelpers.test.js`, `heatmapController.test.js`, `format.test.js`, `heatmapHelpers.test.js`, `warmup.test.js`).
- **CI:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs `pytest -q`, `npm test`, and `npm run build` on every push and pull request to `master`.

### Manual QA Log

Environment: Production deploy (Netlify + Render) tested on Windows Chrome desktop, Chrome DevTools `390×844` emulation (iPhone 12 Pro), and a real Android phone (Dec 2026).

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

### Defects Found and Fixed During QA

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

## 📁 Directory Structure

```text
weather-aware-truck-routing/
├── .github/workflows/
│   └── ci.yml                              # GitHub Actions CI (backend pytest + frontend Vitest/build)
├── .gitattributes                          # Line-ending normalization and binary asset rules
├── CONTRIBUTING.md                         # Development setup, test commands, and commit conventions
├── LICENSE                                 # MIT License
├── PROJECT_OVERVIEW.md                     # In-depth architecture and algorithm blueprint
├── README.md                               # Project documentation and QA log
├── backend/
│   ├── .env.example                        # Backend environment variable template
│   ├── manage.py                           # Django CLI entry point
│   ├── pytest.ini                          # Pytest configuration
│   ├── render.yaml                         # Render web service blueprint
│   ├── requirements.txt                    # Python dependencies
│   ├── config/                             # Django settings, root URLs, WSGI
│   └── trucking/
│       ├── api/                            # Thin views, serializers, exception handler, URLs
│       ├── management/commands/            # Live API smoke checks (check_routes, check_weather, ...)
│       ├── services/                       # Pure business logic (risk, geo, sampling, routing, ...)
│       └── tests/                          # 130 pytest tests across 10 test files
├── docs/
│   ├── DEPLOYMENT.md                       # Render + Netlify deployment steps & checklist
│   ├── screenshot-cards.jpg                # Ranked route cards screenshot
│   ├── screenshot-results.jpg              # Recommended route and 48h heatmap screenshot
│   ├── screenshot-route2.jpg               # Alternative route #2 screenshot
│   └── screenshot-tooltip.jpg              # Route tooltip and heatmap timeline screenshot
├── frontend/
│   ├── .env.example                        # Frontend environment variable template
│   ├── index.html                          # Vite HTML entry point
│   ├── netlify.toml                        # Netlify build & SPA redirect config
│   ├── package.json                        # Frontend dependencies and scripts
│   ├── postcss.config.js                   # PostCSS configuration
│   ├── tailwind.config.js                  # Tailwind CSS configuration
│   ├── vite.config.js                      # Vite bundler and Vitest configuration
│   ├── public/favicon.svg                  # Application favicon
│   └── src/
│       ├── api/                            # Fetch client (60 s timeout) + sample-response.json
│       ├── components/                     # SearchForm, RouteList, RouteCard, MapView, HeatmapLayer, ...
│       ├── hooks/                          # useAnalyze, useHeatmap
│       └── lib/                            # riskColors, format, mapHelpers, heatmapHelpers, __tests__/
└── infra/cloudflare-worker/
    ├── README.md                           # Cloudflare Worker proxy setup notes
    └── worker.js                           # Optional Open-Meteo proxy with X-Proxy-Key & edge cache
```

---

## 🚀 Getting Started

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
  Used to route weather requests through a proxy, e.g. the Cloudflare Worker in `infra/cloudflare-worker`, when the shared hosting IP is rate limited by Open-Meteo.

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

## 🌐 Deployment

The frontend is deployed as a static Vite build on **Netlify** ([`frontend/netlify.toml`](frontend/netlify.toml)), and the backend runs as a Django/Gunicorn web service on **Render** ([`backend/render.yaml`](backend/render.yaml)). An optional **Cloudflare Worker** ([`infra/cloudflare-worker/worker.js`](infra/cloudflare-worker/worker.js)) proxies Open-Meteo requests.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for step-by-step instructions and the live verification checklist.

---

## ⚠️ Known Limitations & Future Improvements

### Known Limitations
- **Car Driving Profile:** Mapbox Directions uses the `driving` profile rather than a commercial truck profile (bridge heights, hazmat, weight restrictions, and truck speed limits are not modeled).
- **Synthetic Alternative Routes & Corridor Overlap:** When the routing provider returns fewer than 3 alternatives, extra routes are generated via perpendicular waypoint offsets (`source: "generated_via"`). On single-highway corridors (e.g., Boise → Salt Lake City), the 3 routes can still share ~75–78% of their path.
- **Parallel Quota Trade-Off:** Because Wave 1 via-candidate requests launch in parallel with the primary request to keep latency low, those via-calls are still issued even when the primary request already returns 3 routes.
- **Strict Lexicographical Ranking:** A small difference in `avg_risk` can outweigh a large travel-time difference (e.g., 2+ hours) when `no_travel_miles`, `severe_miles`, and `high_miles` are tied.
- **Device Timezone:** Departure time uses the browser's device timezone rather than the origin city's local timezone.
- **Forecast Resolution & Free-Tier Limits:** Open-Meteo provides ~10 km grid resolution and is subject to public API rate limits; free Open-Meteo endpoints can rate-limit shared hosting IPs (e.g. Render), so an optional Cloudflare Worker proxy (`infra/cloudflare-worker/`) is provided.
- **Render Free Tier Sleep:** Free Render web services spin down after inactivity, causing a cold-start delay on the first request (`36.16 s` observed in QA-11); the app sends a warm-up request on load.
- **Browser Coverage:** Manual QA covered Chrome (desktop, device emulation, and one Android phone); Safari and Firefox were not tested.

### Future Improvements
- Integrate a dedicated commercial truck routing profile (height/weight/hazmat constraints).
- Convert departure time input to the origin location's local timezone.
- Suggest optimal departure time windows when a trip encounters `Severe` or `No Travel` conditions.
- Add a configurable or time-aware tolerance for `avg_risk` vs. `duration_min` trade-offs.

---

## 🤖 AI-Assisted Development

This project was built with assistance from **Antigravity** (AI coding assistant). All architecture decisions, risk rules, code changes, and test suites were reviewed, verified, and understood by the author.

---

## 🙏 Data Sources & Attribution

- **Weather data:** [Open-Meteo](https://open-meteo.com/) (hourly forecast API)
- **Map tiles:** [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
- **Routing and geocoding:** [Mapbox](https://www.mapbox.com/) (Directions v5 and Geocoding v6, with OSRM/Nominatim fallbacks)

---

## 🤝 Contributing & License

- Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for setup, test commands, and commit guidelines.
- Licensed under the [MIT License](LICENSE).
