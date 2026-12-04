# SPOTTER ASSESSMENT — Weather-Aware Truck Routing
## Build Guide for Antigravity (read fully before doing anything)

> **Note to the agent:** This file is the single source of truth. Do NOT invent rules, thresholds or features that are not written here. If something is ambiguous, pick the option documented in Section 2 ("Decisions & Assumptions") and list it in the README. Work phase by phase (Section 12). After each phase: run tests, show me what changed, and STOP and wait for my approval before the next phase.

---

## 0. How the developer (Jahanzaib) uses this file

1. Create folder `spotter-truck-routing/`, put this file inside it, open the folder in Antigravity.
2. Use **Planning mode**. Paste the "Phase 0" prompt from Section 12.
3. Approve the plan, then run Phase 1, 2, 3 ... one at a time. Never ask the agent to build everything in one go.
4. After every phase ask the agent: *"Explain what you built in simple English, file by file, as if I must explain it in a video."* (needed for the Loom walkthrough).

---

## 1. The assignment (original requirements, condensed)

Build a **React + Django** web app that helps a truck driver choose the safest route based on **weather, load weight and travel time**.

**User enters:** origin & destination, departure date/time, load weight (lb).

**The app must:**
1. Generate **3 route options** using a routing API.
2. Sample weather every **10 / 25 / 50 miles** (user-selectable interval), using the truck's **estimated arrival time (ETA)** at each checkpoint.
3. Calculate weather risk with the risk table + load rules below.
4. **Recommend the best route**, balancing weather risk and travel time.
5. Show all routes, checkpoints, risk levels, ETAs and route summaries **on a map**.
6. Show a **weather heatmap along the trip corridor** with a **0–48 hour forecast slider**.

Third-party APIs for routing, geocoding and weather are allowed. No custom routing engine.

**Risk thresholds**

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

**Load rules**
- Wind ≥55 mph → No Travel for any load
- Wind 45–54 mph AND load >30,000 lb → No Travel
- Wind 35–44 mph AND load >40,000 lb → Severe

**Route recommendation preference (in this order):** fewest Severe miles → fewest High miles → lowest average risk → shortest travel time.

**Deliverables:** GitHub repo, hosted app, 5–10 min Loom walkthrough.
**Grading:** 40% routes/weather/risk/recommendation logic · 40% UI, map & heatmap smoothness/performance · 15% code quality · 5% docs & walkthrough.
**Golden rule:** correctness and clarity over extra features. Do NOT add features that are not listed.

---

## 2. Decisions & Assumptions (document ALL of these in README)

| # | Topic | Decision |
|---|---|---|
| A1 | Range boundaries | Lower bound inclusive. Wind: Moderate [25,35), High [35,45), Severe [45,55), No Travel ≥55. Rain: Moderate [0.10,0.25), High [0.25,0.50), Severe [0.50,1.00] (1.00 is Severe), No Travel >1.00. Snow: Moderate [0.5,1.0), High [1.0,2.0), Severe [2.0,3.0] (3.0 is Severe), No Travel >3.0. |
| A2 | Combining conditions | Checkpoint risk = **worst** level among wind, rain, snow, AFTER applying load rules. Load rules can only raise a level, never lower it. |
| A3 | Wind measure | Use sustained `wind_speed_10m` (mph). Also return `wind_gusts_10m` for display only; gusts are NOT used in classification. |
| A4 | Rain measure | `rain + showers` (in/hr). Snow = `snowfall` (inches of snow per hour). Open-Meteo is called with `precipitation_unit=inch`, `wind_speed_unit=mph`. |
| A5 | Segment ownership | Checkpoints are at mile 0, every `interval` miles, and the destination. Each checkpoint "owns" the stretch from half the gap before it to half the gap after it (clipped to [0, total]). Severe/High/No Travel miles are the sum of owned miles per level. |
| A6 | Numeric risk score | Low=1, Moderate=2, High=3, Severe=4, No Travel=5. Average risk = mile-weighted mean of checkpoint scores. |
| A7 | No Travel in ranking | A route containing any No Travel miles ranks below every route with none. Sort key (ascending): `(no_travel_miles, severe_miles, high_miles, avg_risk, duration_minutes)`. If ALL routes contain No Travel, still rank them but show a clear "Do not travel on any route at this time" warning. |
| A8 | Interval | User selects 10, 25 or 50 miles (default 25). |
| A9 | Region | US trips only (mph / in/hr / lb). Geocoding restricted to `country=us`. |
| A10 | ETA | Cumulative duration along the route at the checkpoint's mile. Weather is taken from the forecast hour nearest to the ETA (UTC). If ETA is beyond the forecast horizon, use the last available hour and flag `forecast_extrapolated=true`. |
| A11 | Routing profile | Provider's normal driving profile (not truck-specific). State this limitation in the README. |
| A12 | Heatmap time base | Slider = hours from the current hour (0–48), labelled with the real local timestamp. |

---

## 3. Tech stack (fixed — do not change without asking)

**Backend:** Python 3.12, Django 5, Django REST Framework, `django-cors-headers`, `requests`, `gunicorn`, `whitenoise`, `python-dotenv`. **No database models needed** (use Django's default SQLite config only because Django requires one). Cache: Django `LocMemCache`. Tests: `pytest`, `pytest-django`, `responses` (to mock HTTP).

**Frontend:** React 18 + Vite (JavaScript, not TypeScript), Tailwind CSS, `react-leaflet` + `leaflet`, `leaflet.heat`, `lucide-react` icons. Plain `fetch` + small custom hooks. No Redux.

**External APIs**
- **Routing + geocoding (primary): Mapbox** — Directions API v5 (`alternatives=true`, up to 2 alternatives → max 3 routes) and Geocoding API. Token lives ONLY in backend env var `MAPBOX_TOKEN`.
- **Routing (fallback if no Mapbox token):** public OSRM demo server `router.project-osrm.org` with `alternatives=3`. Implement behind the same `RoutingProvider` interface. Demo server is best-effort only.
- **Do NOT use OpenRouteService for routes:** its public API only allows alternative routes for trips under ~100 km, which is useless for trucking.
- **Weather:** Open-Meteo Forecast API (free, no key, supports many coordinates per request and hourly data).
- **Basemap tiles:** OpenStreetMap tiles in Leaflet (with attribution).

**Hosting:** Backend → Render (web service, gunicorn). Frontend → Netlify. Repo → GitHub (public).

---

## 4. Architecture & folder structure

```
spotter-truck-routing/
├── README.md
├── SPOTTER_BUILD_GUIDE.md
├── .agents/rules/project.md          # copy of Section 11 rules
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── .env.example
│   ├── config/                       # settings.py, urls.py, wsgi.py
│   └── trucking/
│       ├── api/                      # views.py, serializers.py, urls.py
│       ├── services/                 # pure, framework-independent logic
│       │   ├── risk.py               # classify_checkpoint(), load rules
│       │   ├── geo.py                # haversine, polyline interpolation
│       │   ├── sampling.py           # checkpoints + owned miles + ETA
│       │   ├── routing.py            # RoutingProvider, MapboxProvider, OsrmProvider
│       │   ├── geocoding.py
│       │   ├── weather.py            # Open-Meteo batching + cache
│       │   ├── recommend.py          # route metrics + ranking
│       │   ├── heatmap.py            # corridor points + 48h risk grid
│       │   └── analyze.py            # orchestrates the pipeline
│       └── tests/                    # test_risk.py, test_sampling.py, test_recommend.py, test_api.py ...
└── frontend/
    ├── package.json, vite.config.js, .env.example
    └── src/
        ├── api/client.js
        ├── components/               # SearchForm, PlaceAutocomplete, RouteList, RouteCard,
        │                             # MapView, CheckpointMarker, HeatmapLayer, TimeSlider,
        │                             # RiskBadge, Legend, ErrorBanner, Skeletons
        ├── hooks/                    # useAnalyze.js, useHeatmap.js
        ├── lib/                      # riskColors.js, format.js
        └── App.jsx
```

**Rule:** `risk.py`, `geo.py`, `sampling.py`, `recommend.py` must be pure functions (no Django, no network) so they are trivially unit-testable.

---

## 5. Risk engine spec (`services/risk.py`)

```
LEVELS = ["low", "moderate", "high", "severe", "no_travel"]   # index = severity

wind_level(mph):   <25 low | <35 moderate | <45 high | <55 severe | else no_travel
rain_level(in_hr): <0.10 low | <0.25 moderate | <0.50 high | <=1.00 severe | else no_travel
snow_level(in_hr): <0.5 low | <1.0 moderate | <2.0 high | <=3.0 severe | else no_travel

classify(wind_mph, rain_in_hr, snow_in_hr, load_lb) -> {
    level, score, drivers: [{condition, level, reason}], load_rule_applied: str|None
}
  base = max(wind_level, rain_level, snow_level)
  if wind >= 55: no_travel                                  # any load
  elif 45 <= wind < 55 and load_lb > 30000: no_travel       # load rule
  elif 35 <= wind < 45 and load_lb > 40000: raise to at least severe
  final = max(base, load_rule_result)
```

`reason` must be human readable, e.g. `"Wind 50 mph with 35,000 lb load → No Travel (45–54 mph and load >30,000 lb)"`. The UI shows this in checkpoint popups.

### Mandatory unit tests (write these FIRST)

Wind only (load 20,000): 24.9→low · 25→moderate · 34.9→moderate · 35→high · 44.9→high · 45→severe · 54.9→severe · 55→no_travel.
Rain only: 0.099→low · 0.10→moderate · 0.249→moderate · 0.25→high · 0.50→severe · 1.00→severe · 1.01→no_travel.
Snow only: 0.49→low · 0.5→moderate · 1.0→high · 2.0→severe · 3.0→severe · 3.01→no_travel.
Load rules: wind 50 + 30,001 lb→no_travel · wind 50 + 30,000 lb→severe · wind 40 + 40,001 lb→severe · wind 40 + 40,000 lb→high · wind 55 + 0 lb→no_travel · wind 55 + 80,000 lb→no_travel · wind 30 + 80,000 lb→moderate (load has no effect).
Combination: wind 20 + rain 0.6→severe · wind 40 (high) + rain 0.3 (high) + 45,000 lb→severe · all zero→low.

---

## 6. Routing, sampling, ETA, weather spec

**Routing (`routing.py`)**
- `RoutingProvider.get_routes(origin, destination) -> list[Route]`.
- Mapbox request: `GET /directions/v5/mapbox/driving/{lng,lat;lng,lat}?alternatives=true&geometries=geojson&overview=full&annotations=distance,duration`.
- Normalize to: `{id, summary, distance_mi, duration_min, coordinates:[[lng,lat],...], cumulative_miles[], cumulative_seconds[]}` (arrays aligned to coordinates, built from the annotation arrays; if annotations are missing, distribute duration proportionally to distance).
- Provider may return fewer than 3 routes. Return what exists and include `routes_returned` in the response; the UI shows a small note. (Optional later improvement: create extra candidates through an offset via-point and de-duplicate by geometry similarity.)
- Cache by (origin, destination) for 10 minutes. Meters → miles: ÷ 1609.344.

**Sampling (`sampling.py`)**
- Given route + interval, produce checkpoints at mile 0, interval, 2×interval … and the final destination point (no duplicate near the end).
- Interpolate lat/lng and cumulative seconds along the polyline (linear between vertices).
- `eta = departure_utc + seconds_at_checkpoint`.
- Compute `owned_miles` per checkpoint as in assumption A5.

**Weather (`weather.py`)**
- Open-Meteo: `hourly=wind_speed_10m,wind_gusts_10m,rain,showers,snowfall`, `wind_speed_unit=mph`, `precipitation_unit=inch`, `timezone=UTC`, `forecast_days=7`.
- One HTTP request can carry many comma-separated lat/lng pairs. Chunk into batches (≤ 50 locations), run chunks **in parallel** (ThreadPoolExecutor, max 4–6 workers), retry once on failure with a short timeout (10 s).
- Cache per rounded (lat, lng) with 30-min TTL. De-duplicate identical locations across routes before calling.
- Pick the hourly index nearest the ETA. Return `{wind_mph, gust_mph, rain_in_hr, snow_in_hr, forecast_time}`.
- If weather fails for a checkpoint, mark it `weather_unavailable=true`, treat as unknown (do not silently treat as Low), and surface a warning.

---

## 7. Recommendation spec (`services/recommend.py`)

Per route metrics: `severe_miles, high_miles, no_travel_miles, moderate_miles, avg_risk (A6), duration_min, distance_mi, worst_level`.
Rank with the sort key in assumption A7. Output `rank` (1 = best), `recommended=true` for rank 1, and a plain-English `explanation`, e.g. *"Route B has 0 severe miles vs 12 on Route A, and only 8 min longer."* Include a comparison against the fastest route.

Tests: A (severe 0, high 30) beats B (severe 5, high 0) · equal severe & high → lower avg risk wins · all equal → shorter duration wins · route with no_travel miles ranks below any without · single route works · ties are stable.

---

## 8. API contract

`GET /api/health/` → `{ "status": "ok" }`

`GET /api/geocode/?q=chicago` → `{ results: [{label, lat, lng}] }` (max 5, US only)

`POST /api/analyze/`
```json
{
  "origin": {"lat": 41.88, "lng": -87.63, "label": "Chicago, IL"},
  "destination": {"lat": 39.74, "lng": -104.99, "label": "Denver, CO"},
  "departure_time": "2026-12-06T08:00:00-06:00",
  "load_lb": 42000,
  "interval_miles": 25
}
```
Response:
```json
{
  "routes": [{
    "id": "route-1", "summary": "via I-80 W", "distance_mi": 1004.2, "duration_min": 905,
    "arrival_time": "...", "geometry": {"type": "LineString", "coordinates": []},
    "metrics": {"severe_miles": 0, "high_miles": 30, "no_travel_miles": 0, "avg_risk": 1.4},
    "rank": 1, "recommended": true,
    "checkpoints": [{
      "mile": 25, "lat": 0, "lng": 0, "eta": "...", "owned_miles": 25,
      "weather": {"wind_mph": 18, "gust_mph": 26, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
      "risk": {"level": "low", "score": 1, "reason": "..."},
      "forecast_extrapolated": false, "weather_unavailable": false
    }]
  }],
  "recommended_route_id": "route-1",
  "explanation": "...",
  "warnings": [],
  "routes_returned": 3
}
```
Geometry sent to the frontend must be **simplified** (Douglas-Peucker, ≤ ~1500 points per route). Full-resolution geometry is used only server-side for sampling.

`POST /api/heatmap/`
```json
{ "route_ids": ["route-1","route-2","route-3"], "load_lb": 42000, "analysis_id": "optional" }
```
Returns `{ start_time, hours: 49, points: [{lat, lng, intensity: [49 numbers 0..1], level: [49 level indexes]}] }`. See Section 9.
(Simplest implementation: frontend sends the three route geometries or a server-side cache key from /analyze. Choose the simplest that works, document it.)

Validation: origin/destination required and different; `load_lb` 0–80,000; `interval_miles` ∈ {10,25,50}; departure not more than ~1 hour in the past and not beyond forecast horizon (return a clear 400 message). All errors are JSON `{error, detail}`.

---

## 9. Heatmap spec

- Corridor points: along each route every ~25 miles plus lateral offsets (0, ±12 miles perpendicular), de-duplicated, **capped at ~150 points total**.
- ONE batched Open-Meteo call (chunked) with `forecast_hours=49` for these points; compute the risk score per point per hour **on the server** using the same `classify()` and the user's load.
- Intensity mapping: low 0.05 · moderate 0.30 · high 0.55 · severe 0.80 · no_travel 1.0.
- **The slider must be 100% client-side**: all 49 hours arrive in one response; moving the slider only swaps the intensity array and calls `heatLayer.setLatLngs()` (no refetch, no remount). Throttle updates with `requestAnimationFrame`.
- Heat gradient: green (0.2) → yellow (0.4) → orange (0.6) → red (0.8) → dark maroon (1.0). Radius ~30, blur ~25.
- Heatmap loads **after** the routes render (lazy), with its own loading state, so the main result appears fast.
- Show the real timestamp for the slider position, and a legend.

---

## 10. UI / UX spec

**Layout (desktop):** left sidebar (~380px): form on top, results below. Right: full-height map. Heatmap slider docked at the bottom of the map. **Mobile:** map on top, sidebar becomes a scrollable bottom sheet.

**Form:** origin & destination autocomplete (debounce 300 ms), `datetime-local` departure input, load weight (lb) numeric input with preset chips (10k / 30k / 42k / 80k), interval segmented control (10 / 25 / 50 mi), primary button "Find safest route". Inline validation messages.

**Results list:** one card per route, sorted by rank. Recommended card has a green "Recommended" badge and a one-line explanation. Each card: name/summary, distance, duration, arrival time, miles by risk (Severe / High), average risk badge, worst level badge. Clicking a card selects it and highlights it on the map. Compact "Compare" row showing the delta vs fastest route.

**Map:** each route a distinct colour; recommended route thicker and on top; selected route highlighted, others dimmed. Checkpoint markers are small circles filled with the risk colour (consider an icon/letter too, not colour alone). Popup on click: mile, ETA, wind/rain/snow values, risk level, and the **reason text**. Origin/destination pins. Fit bounds to all routes after analysis. Layer toggle for heatmap on/off.

**Risk colours:** Low `#22c55e` · Moderate `#eab308` · High `#f97316` · Severe `#ef4444` · No Travel `#7f1d1d`.

**States (mandatory):** initial empty state, skeleton loaders, separate loading state for heatmap, friendly error banner with retry, "No Travel" warning banner, "provider returned N routes" note, weather-unavailable warning.

**Look & feel:** clean, modern, lots of whitespace, rounded cards, one accent colour, readable typography (Inter), keyboard accessible, adequate contrast, responsive down to 360px.

---

## 11. Rules for the agent (copy into `.agents/rules/project.md`, mode: Always On)

```
- Follow SPOTTER_BUILD_GUIDE.md exactly. Never invent thresholds, features or endpoints.
- Work in small phases. After each phase: run tests, summarise changes, STOP for approval.
- Keep business logic in pure functions under backend/trucking/services. Views stay thin.
- Write unit tests BEFORE implementing risk.py, sampling.py and recommend.py.
- Never put API tokens in code or the frontend. Use env vars and keep .env.example updated.
- Type hints + short docstrings on all Python functions. Small functions, clear names, no dead code.
- Frontend: functional components, hooks, no prop-drilling beyond two levels, no giant files (>250 lines).
- Never fake or hardcode weather/route data to make something "work". If an API fails, surface an error.
- Do not add libraries that are not in the guide without asking.
- Explain unfamiliar code simply when asked; the developer must be able to explain every module in a video.
- Commit-ready code: no console.log leftovers, no commented-out code, no TODO without a note.
```

---

## 12. Phase prompts (paste one at a time, in Planning mode)

### Phase 0 — Bootstrap
```text
Read SPOTTER_BUILD_GUIDE.md completely. Then:
1. Create .agents/rules/project.md from Section 11 (Always On).
2. Scaffold the repo exactly as Section 4: Django 5 project "config" + app "trucking" with DRF, CORS, whitenoise, python-dotenv, pytest config, .env.example (MAPBOX_TOKEN, DJANGO_SECRET_KEY, DEBUG, ALLOWED_HOSTS, CORS_ALLOWED_ORIGINS); and a Vite + React + Tailwind frontend with react-leaflet, leaflet, leaflet.heat, lucide-react installed.
3. Add GET /api/health/ and make `pytest` pass with one trivial test.
4. Add a .gitignore (venv, node_modules, .env, __pycache__, dist), and a short README stub.
Do NOT implement business logic yet. Show me the plan first, then wait for approval.
```

### Phase 1 — Risk engine (tests first)
```text
Implement backend/trucking/services/risk.py per Section 5 and assumptions A1–A3.
First write backend/trucking/tests/test_risk.py containing EVERY test case listed in Section 5 (parametrized), run them (they should fail), then implement until all pass.
Return a reason string for each driver and for any load rule applied. No Django imports in risk.py. Show me the test output.
```

### Phase 2 — Geo, sampling, ETA (tests first)
```text
Implement services/geo.py (haversine in miles, point-at-distance interpolation along a polyline, Douglas-Peucker simplification) and services/sampling.py per Section 6 and assumptions A5, A8, A10.
Write tests first with a small synthetic route (e.g. a straight 100-mile line with known cumulative durations): checkpoint count and miles for intervals 10/25/50, destination always included without duplicates, owned_miles sum equals total distance, ETA = departure + interpolated seconds, short routes (< interval) still give origin + destination.
```

### Phase 3 — Routing + geocoding providers
```text
Implement services/routing.py (RoutingProvider interface, MapboxProvider, OsrmProvider fallback) and services/geocoding.py per Section 3 and 6. Normalize to the Route structure in Section 6, including cumulative_miles and cumulative_seconds from annotations. Cache results. Handle: no route found, provider timeout, fewer than 3 routes, invalid token.
Write tests with the `responses` library using realistic mocked JSON. Do not call real APIs in tests. Then add a tiny management command or script I can run manually with my real token to print the 3 routes (distance/duration) for Chicago → Denver.
```

### Phase 4 — Weather service
```text
Implement services/weather.py per Section 6: batched, parallel, cached Open-Meteo requests with mph/inch units, nearest-hour selection by ETA, extrapolation flag, per-checkpoint failure handling.
Tests with mocked Open-Meteo JSON: correct hour picked for a given ETA, ETA beyond horizon sets the flag, multi-location response parsed in the right order, batching splits >50 locations, cache hit avoids a second HTTP call, failure marks weather_unavailable.
```

### Phase 5 — Recommendation + /api/analyze
```text
Implement services/recommend.py (Section 7 and assumptions A5–A7) and services/analyze.py that orchestrates: validate → routes → sampling → weather → classify each checkpoint → metrics → ranking → explanation. Add POST /api/analyze/ and GET /api/geocode/ per Section 8 with serializer validation and consistent JSON errors.
Write recommend tests first (every case in Section 7) plus an API test with all external calls mocked. Simplify geometry before returning. Show me an example response.
```

### Phase 6 — Frontend: form + results (no map yet)
```text
Build the frontend per Section 10: SearchForm with PlaceAutocomplete (debounced), load weight with preset chips, interval control, validation; useAnalyze hook; RouteList/RouteCard with Recommended badge, metrics, risk badges; loading skeletons and error banner. Use src/lib/riskColors.js as the single source of risk colours. Backend base URL from VITE_API_BASE_URL. Keep components small. Responsive layout skeleton (sidebar + map placeholder).
```

### Phase 7 — Map
```text
Add MapView (react-leaflet): draw all routes (distinct colours, recommended thicker), selected-route highlight, dimming of others, origin/destination pins, checkpoint markers coloured by risk with popups (mile, ETA, wind/rain/snow, level, reason), fit-bounds after analysis. Sync selection between RouteCard and map. Memoize markers (React.memo), avoid re-rendering the whole map on hover. Cap rendered markers sensibly for 10-mile intervals on long routes.
```

### Phase 8 — Heatmap + slider
```text
Implement services/heatmap.py + POST /api/heatmap/ per Section 9 (corridor points capped ~150, one batched weather call with forecast_hours=49, server-side risk per hour using the user's load). Tests: point cap respected, 49 values per point, intensity mapping, load affects result.
Frontend: HeatmapLayer using leaflet.heat, TimeSlider 0–48h (client-side only, update via setLatLngs, requestAnimationFrame throttling), real timestamp label, legend, on/off toggle, lazy loading after routes render with its own loading state.
```

### Phase 9 — Polish, performance, edge cases
```text
Do a polish pass without adding features: empty/error/loading states, "No Travel on all routes" banner, routes_returned note, weather-unavailable warning, mobile layout (bottom sheet), keyboard accessibility, consistent spacing/typography. Profile and fix any slowness: unnecessary re-renders, large payloads (check response sizes), slow API calls (log timings per stage in the backend). Report timings for Chicago → Denver, 25-mile interval.
```

### Phase 10 — Docs & deployment
```text
Write README.md (Section 14 template). Add backend deployment config for Render (gunicorn, whitenoise, env vars, PYTHON_VERSION) and frontend config for Netlify (build command, publish dir, VITE_API_BASE_URL). Make sure CORS_ALLOWED_ORIGINS is env-driven. Give me exact step-by-step instructions for deploying both and for testing the live URLs.
```

### Phase 11 — Final review (agent as reviewer)
```text
Act as a strict reviewer for this assessment. Check against SPOTTER_BUILD_GUIDE.md: every requirement in Section 1, every assumption A1–A12 implemented, all tests passing, no hardcoded tokens, README accuracy. Produce a checklist with PASS/FAIL and fix every FAIL. Then write a "Loom talking points" list for me.
```

### Utility prompts
```text
BUG: <what I did> → <what I expected> → <what happened>. Find the root cause first, explain it in simple terms, propose the smallest fix, add a regression test, then apply it.
```
```text
EXPLAIN: Explain <file/module> in simple English: what it does, inputs/outputs, one worked example with real numbers, and what could go wrong.
```
```text
SLOW: The <action> feels slow. Measure first (timings/payload size/re-renders), tell me the top 3 causes, fix the biggest, re-measure.
```

---

## 13. Deployment notes

- **Render (backend):** Root dir `backend`, build `pip install -r requirements.txt`, start `gunicorn config.wsgi:application`. Env: `DJANGO_SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` (the Netlify URL), `MAPBOX_TOKEN`, `PYTHON_VERSION`. Free instances can sleep when idle, so open `/api/health/` a few minutes before sharing the link or recording the Loom.
- **Netlify (frontend):** Base dir `frontend`, build `npm run build`, publish `dist`, env `VITE_API_BASE_URL=https://<render-app>.onrender.com`.
- Test the LIVE site end-to-end (not only localhost) before submitting.

---

## 14. README template (must contain)

1. Project title, one-paragraph summary, live URL, Loom link.
2. Screenshot or GIF of results + heatmap.
3. Features (exactly the assignment list).
4. Architecture diagram or short description + folder structure.
5. How the risk engine works: tables, load rules, boundary decisions (A1–A12).
6. How recommendation ranking works (sort key + example).
7. How ETA-based weather sampling works.
8. APIs used and why (including why OpenRouteService was not used for alternatives).
9. Performance decisions (batching, caching, server-side heatmap grid, client-side slider, geometry simplification).
10. Local setup (backend + frontend), env vars, running tests.
11. Testing summary (what is covered).
12. Known limitations (car profile not truck-specific; provider may return < 3 routes; forecast resolution ~ 10 km; free API limits) and future improvements (truck-specific routing, suggest better departure time).
13. "AI-assisted development" note: tools used and that all code was reviewed and understood by the author.

## 15. Loom outline (5–10 min)

1. 0:00 Problem + demo of a real trip (Chicago → Denver, 42,000 lb) — 1.5 min
2. Show 3 routes, recommended route and why (metrics) — 1.5 min
3. Click checkpoints: ETA-based weather + reason text — 1 min
4. Heatmap + slider (show it is smooth) — 1 min
5. Code tour: risk.py + its tests (boundaries, load rules) — 2 min
6. Code tour: sampling/ETA → weather batching/caching → recommend.py — 2 min
7. Deployment, tradeoffs, limitations, what I'd improve — 1 min

## 16. Final QA checklist (tester mindset)

- [ ] Wind 54.9 / 55 behave correctly with light and heavy loads (UI and API)
- [ ] 30,000 vs 30,001 lb and 40,000 vs 40,001 lb boundaries
- [ ] Interval 10 / 25 / 50 changes checkpoint counts
- [ ] Short trip (< 25 mi) and long trip (> 1,000 mi) both work
- [ ] Same origin and destination → clear validation error
- [ ] Departure in the past / far future → clear error
- [ ] Open-Meteo down → warning, app does not crash
- [ ] Mapbox token missing/invalid → clear error (or OSRM fallback)
- [ ] Provider returns fewer than 3 routes → note shown
- [ ] Heatmap slider smooth at 0, 24, 48 h; toggle works
- [ ] Mobile (360px) and desktop layouts
- [ ] No secrets in repo; `.env.example` complete
- [ ] All tests green; README steps work on a fresh clone
- [ ] Live URLs tested after deployment
