# Open-Meteo Cloudflare Worker Proxy

Free-tier Open-Meteo requests from shared hosting IPs (such as Render) can receive `HTTP 429` rate limits. This lightweight Cloudflare Worker proxies and edge-caches `/v1/forecast` requests.

## Setup Steps

1. **Create the Worker:**
   - In the Cloudflare dashboard, go to **Workers & Pages** → **Create** → **Create Worker**.
   - Paste the contents of [`worker.js`](worker.js) and click **Deploy**.
   - Note your Worker URL, e.g. `https://open-meteo-proxy.<your-subdomain>.workers.dev`.

2. **Add the `PROXY_KEY` Secret:**
   - Open your Worker → **Settings** → **Variables and Secrets** → **Add**.
   - Set **Type** to **Secret**, **Name** to `PROXY_KEY`, and **Value** to a random secret string.
   - Save and redeploy if prompted.

3. **Configure Render Environment Variables:**
   - In your Render backend service → **Environment**, add:
     - `OPEN_METEO_BASE_URL` = `https://open-meteo-proxy.<your-subdomain>.workers.dev/v1/forecast`
     - `OPEN_METEO_PROXY_KEY` = `<same secret value as PROXY_KEY>`
   - Save changes to trigger a redeploy.
