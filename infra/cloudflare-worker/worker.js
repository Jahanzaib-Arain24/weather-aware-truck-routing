export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method !== "GET" || url.pathname !== "/v1/forecast") {
      return new Response("Not found", { status: 404 });
    }
    if (env.PROXY_KEY && request.headers.get("X-Proxy-Key") !== env.PROXY_KEY) {
      return new Response("Forbidden", { status: 403 });
    }
    const upstream = "https://api.open-meteo.com/v1/forecast" + url.search;
    const resp = await fetch(upstream, {
      headers: { "User-Agent": "weather-aware-truck-routing" },
      cf: { cacheTtl: 900, cacheEverything: true },
    });
    return new Response(resp.body, {
      status: resp.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=900" },
    });
  },
};
