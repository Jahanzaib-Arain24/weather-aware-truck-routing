const DEFAULT_MAX_POINTS = 600
const DEFAULT_COORD_DECIMALS = 4

function roundCoord(value, decimals = DEFAULT_COORD_DECIMALS) {
  const factor = 10 ** decimals
  return Math.round(value * factor) / factor
}

/**
 * Downsample [lng, lat] coordinates to at most `maxPoints`, rounding each coordinate
 * to `decimals` decimal places and always preserving the first and last point.
 */
export function downsampleCoordinates(
  coordinates,
  maxPoints = DEFAULT_MAX_POINTS,
  decimals = DEFAULT_COORD_DECIMALS
) {
  if (!Array.isArray(coordinates)) return []

  const cleaned = []
  for (const pt of coordinates) {
    if (!Array.isArray(pt) || pt.length < 2) continue
    const lng = Number(pt[0])
    const lat = Number(pt[1])
    if (!Number.isFinite(lng) || !Number.isFinite(lat)) continue
    cleaned.push([roundCoord(lng, decimals), roundCoord(lat, decimals)])
  }

  if (cleaned.length <= maxPoints || maxPoints < 2) {
    return cleaned
  }

  const result = []
  const lastIdx = cleaned.length - 1
  let prevPicked = -1

  for (let i = 0; i < maxPoints; i++) {
    const idx = i === maxPoints - 1 ? lastIdx : Math.round((i * lastIdx) / (maxPoints - 1))
    if (idx !== prevPicked) {
      result.push(cleaned[idx])
      prevPicked = idx
    }
  }

  return result
}

/**
 * Build the POST /api/heatmap/ request body from analyze response routes and load_lb.
 */
export function buildHeatmapRequestPayload(routes, loadLb, maxPointsPerRoute = DEFAULT_MAX_POINTS) {
  if (!Array.isArray(routes)) return { routes: [], load_lb: Number(loadLb) || 0 }

  const formattedRoutes = routes
    .slice(0, 3)
    .map((route) => ({
      id: String(route.id),
      coordinates: downsampleCoordinates(route.geometry?.coordinates, maxPointsPerRoute),
    }))
    .filter((route) => route.id && route.coordinates.length >= 2)

  return {
    routes: formattedRoutes,
    load_lb: Number(loadLb) || 0,
  }
}

/**
 * Convert heatmap API points at `hourIndex` into leaflet.heat [lat, lng, intensity] tuples.
 * Skips points with null/non-finite intensity or invalid coordinates while preserving order.
 */
export function toHeatLatLngs(points, hourIndex) {
  if (!Array.isArray(points) || !Number.isInteger(hourIndex) || hourIndex < 0) {
    return []
  }

  const result = []
  for (const pt of points) {
    if (!pt || !Array.isArray(pt.intensity)) continue
    const lat = Number(pt.lat)
    const lng = Number(pt.lng)
    const raw = pt.intensity[hourIndex]
    if (raw === null || raw === undefined) continue
    const val = Number(raw)
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || !Number.isFinite(val)) continue
    result.push([lat, lng, val])
  }
  return result
}

/**
 * Map Leaflet zoom level to heatmap point radius in pixels (clamped 14..42).
 * Zoom 4 -> 18 px, zoom 8 -> 35 px.
 */
export function zoomToHeatRadius(zoom) {
  const z = Number(zoom)
  if (!Number.isFinite(z)) return 18
  const raw = Math.round(18 + (z - 4) * 4.25)
  return Math.max(14, Math.min(42, raw))
}

/**
 * Format the real timestamp for `startTimeIso + hourOffset` hours in `timeZone`
 * along with the `+Nh` offset label.
 */
export function formatHeatmapTimestamp(startTimeIso, hourOffset = 0, timeZone = undefined) {
  const offset = Number.isFinite(Number(hourOffset)) ? Math.max(0, Math.round(Number(hourOffset))) : 0
  const offsetText = `+${offset}h`

  if (!startTimeIso) {
    return { timestampText: '—', offsetText }
  }

  const baseMs = Date.parse(startTimeIso)
  if (Number.isNaN(baseMs)) {
    return { timestampText: '—', offsetText }
  }

  const targetDate = new Date(baseMs + offset * 3_600_000)
  const opts = {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  }
  if (timeZone) opts.timeZone = timeZone

  return {
    timestampText: new Intl.DateTimeFormat('en-US', opts).format(targetDate),
    offsetText,
  }
}

/**
 * Reduce [lat, lng, intensity] points to at most one point per `cellSizeDeg` x `cellSizeDeg`
 * grid cell, keeping the highest intensity in each cell (never summing).
 */
export function reduceToMaxPerCell(latLngs, cellSizeDeg = 0.25) {
  if (!Array.isArray(latLngs) || !Number.isFinite(cellSizeDeg) || cellSizeDeg <= 0) {
    return []
  }

  const cells = new Map()
  for (const pt of latLngs) {
    if (!Array.isArray(pt) || pt.length < 3) continue
    const lat = Number(pt[0])
    const lng = Number(pt[1])
    const raw = pt[2]
    if (raw === null || raw === undefined) continue
    const intensity = Number(raw)
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || !Number.isFinite(intensity)) continue

    const row = Math.floor(lat / cellSizeDeg)
    const col = Math.floor(lng / cellSizeDeg)
    const key = `${row}:${col}`
    const existing = cells.get(key)
    if (!existing || intensity > existing[2]) {
      cells.set(key, [lat, lng, intensity])
    }
  }

  return Array.from(cells.values())
}

/**
 * Wrap a leaflet.heat layer's `_redraw` method so a pending rAF callback never
 * throws if the layer was removed from the map (`this._map === null`).
 */
export function guardHeatLayerRedraw(layer) {
  if (!layer || typeof layer._redraw !== 'function' || layer._redrawGuarded) {
    return layer
  }
  const originalRedraw = layer._redraw
  layer._redraw = function guardedRedraw(...args) {
    if (!this._map) {
      this._frame = null
      return undefined
    }
    return originalRedraw.apply(this, args)
  }
  layer._redrawGuarded = true
  return layer
}

/**
 * Pick the initial heatmap hour index closest to `departureTimeIso` when it falls
 * within `[0, maxHours]` hours of `startTimeIso`; otherwise fall back to `0`.
 */
export function getInitialHeatmapHourIndex(startTimeIso, departureTimeIso, maxHours = 48) {
  if (!startTimeIso || !departureTimeIso) return 0
  const startMs = Date.parse(startTimeIso)
  const depMs = Date.parse(departureTimeIso)
  if (Number.isNaN(startMs) || Number.isNaN(depMs)) return 0

  const diffHours = Math.round((depMs - startMs) / 3_600_000)
  if (diffHours < 0 || diffHours > maxHours) return 0
  return diffHours
}
