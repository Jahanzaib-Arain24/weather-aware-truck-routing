# Deployment Guide (Render + Netlify)

This guide covers deploying the Django backend to **Render** and the React/Vite frontend to **Netlify**.

---

## 1. Deploy Backend on Render

1. Push your repository to GitHub.
2. In the Render dashboard, click **New +** → **Web Service** and connect your GitHub repository.
3. Configure the service settings:
   - **Root Directory:** `backend`
   - **Runtime:** Python 3
   - **Build Command:**
     ```bash
     pip install -r requirements.txt && python manage.py collectstatic --noinput
     ```
   - **Start Command:**
     ```bash
     gunicorn config.wsgi:application
     ```
   - **Health Check Path:** `/api/health/`
4. Add the following **Environment Variables** in Render:
   - `PYTHON_VERSION`: `3.12.7`
   - `DEBUG`: `False`
   - `DJANGO_SECRET_KEY`: a strong random secret string (or click **Generate**)
   - `ALLOWED_HOSTS`: `<your-render-service>.onrender.com`
   - `CORS_ALLOWED_ORIGINS`: `https://<your-netlify-site>.netlify.app` *(exact URL, **no trailing slash**)*
   - `MAPBOX_TOKEN`: your Mapbox public/secret token with Directions and Geocoding scopes
5. Click **Create Web Service** and wait for the deploy to succeed.
6. Verify the backend is live by opening:
   `https://<your-render-service>.onrender.com/api/health/`
   You should see `{"status":"ok"}`.

> **Note on Render free instances:** Free Render web services spin down after ~15 minutes of inactivity. The first request after sleep can take 30–60 seconds while the container wakes up. Always open `/api/health/` a few minutes before sharing the live link or recording a demo.

---

## 1b. Weather Proxy (Recommended on Render)

Open-Meteo's free API can return `HTTP 429` on shared Render egress IPs. If that happens, deploy the included Cloudflare Worker in [`infra/cloudflare-worker/`](../infra/cloudflare-worker/README.md) and set these optional Render environment variables:

- `OPEN_METEO_BASE_URL`: `https://<your-worker>.workers.dev/v1/forecast`
- `OPEN_METEO_PROXY_KEY`: `<your-worker-proxy-key>`

---

## 2. Deploy Frontend on Netlify

1. In the Netlify dashboard, click **Add new site** → **Import an existing project** and connect your GitHub repository.
2. Configure the build settings (these match `frontend/netlify.toml`):
   - **Base directory:** `frontend`
   - **Build command:** `npm run build`
   - **Publish directory:** `dist`
3. Add the **Environment Variable** in Netlify (**Site configuration** → **Environment variables**):
   - `VITE_API_BASE_URL`: `https://<your-render-service>.onrender.com` *(exact Render URL, **no trailing slash**)*
4. Deploy the site.
5. Once Netlify assigns your URL (e.g. `https://spotter-weather-routing.netlify.app`), go back to Render's **Environment Variables** and make sure `CORS_ALLOWED_ORIGINS` matches that exact Netlify URL **without a trailing slash**. Trigger a redeploy on Render if you updated `CORS_ALLOWED_ORIGINS`.

---

## 3. Live Site Test Checklist

Run through these checks on the live Netlify URL (not `localhost`):

- [ ] **Wake Render first:** Open `https://<your-render-service>.onrender.com/api/health/` and confirm `200 OK` (`{"status":"ok"}`).
- [ ] **Autocomplete & Geocoding:** Type a US city (e.g. `Chicago`) in Origin and Destination; confirm dropdown suggestions appear without CORS errors in DevTools.
- [ ] **Route Analysis:** Run `Chicago, IL` → `Denver, CO` with `42000` lb load and `25` mi interval; confirm 3 routes, recommended badge, explanation text, and ETA-based checkpoint popups.
- [ ] **Load Rule Boundary:** Test wind/load classification and verify `Severe` / `No Travel` badges render correctly.
- [ ] **48-Hour Heatmap & Slider:** Wait for the heatmap layer to load after routes render, toggle it on/off, and scrub the 0–48 h slider smoothly.
- [ ] **Validation & Error Handling:** Submit identical origin and destination (or invalid input) and confirm a clean error banner is shown.
- [ ] **Mobile & Desktop Layout:** Check both desktop (`>= 1024px`) and mobile (`360px`) viewports.
