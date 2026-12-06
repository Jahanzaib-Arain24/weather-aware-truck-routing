import { getRiskMeta } from './riskColors'
import { formatDuration, formatMiles, formatRouteSummary } from './format'

export const ROUTE_COLORS = ['#2563eb', '#7c3aed', '#0d9488', '#db2777']

export const MAP_PANES = {
  hitLines: { name: 'routes-hit', zIndex: 405 },
  routesOther: { name: 'routes-other', zIndex: 410 },
  routesRecommended: { name: 'routes-recommended', zIndex: 420 },
  routesSelected: { name: 'routes-selected', zIndex: 430 },
  checkpoints: { name: 'checkpoints-pane', zIndex: 450 },
  endpoints: { name: 'endpoints-pane', zIndex: 460 },
}

/**
 * Return a distinct hex colour for a route by its index in the response list.
 */
export function getRouteColor(index) {
  return ROUTE_COLORS[Math.abs(index) % ROUTE_COLORS.length]
}

/**
 * Convert GeoJSON [lng, lat] coordinate pairs to Leaflet [lat, lng] pairs.
 */
export function toLatLngPositions(coordinates) {
  if (!Array.isArray(coordinates)) return []
  const result = []
  for (const pt of coordinates) {
    if (Array.isArray(pt) && pt.length >= 2) {
      const lng = Number(pt[0])
      const lat = Number(pt[1])
      if (Number.isFinite(lat) && Number.isFinite(lng)) {
        result.push([lat, lng])
      }
    }
  }
  return result
}

/**
 * Compute Leaflet [[minLat, minLng], [maxLat, maxLng]] bounds across all routes.
 */
export function getAllRoutesBounds(routes) {
  if (!Array.isArray(routes) || routes.length === 0) return null
  let minLat = Infinity
  let maxLat = -Infinity
  let minLng = Infinity
  let maxLng = -Infinity
  let hasPoint = false

  for (const route of routes) {
    const coords = route?.geometry?.coordinates
    if (!Array.isArray(coords)) continue
    for (const pt of coords) {
      if (!Array.isArray(pt) || pt.length < 2) continue
      const lng = Number(pt[0])
      const lat = Number(pt[1])
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue
      hasPoint = true
      if (lat < minLat) minLat = lat
      if (lat > maxLat) maxLat = lat
      if (lng < minLng) minLng = lng
      if (lng > maxLng) maxLng = lng
    }
  }

  return hasPoint
    ? [
        [minLat, minLng],
        [maxLat, maxLng],
      ]
    : null
}

/**
 * Sort routes so drawing order is: others -> recommended -> selected (drawn last, on top).
 */
export function sortRoutesForDrawing(routes, selectedRouteId) {
  if (!Array.isArray(routes)) return []
  const priority = (route) => {
    if (route.id === selectedRouteId) return 2
    if (route.recommended) return 1
    return 0
  }
  return [...routes].sort((a, b) => priority(a) - priority(b))
}

/**
 * Return CircleMarker pathOptions + radius for a checkpoint's risk level (6 states).
 * Severe/No Travel are larger with thick outlines; unknown has a distinct dashed outline.
 */
export function getCheckpointMarkerStyle(level) {
  const key = level || 'unknown'
  const meta = getRiskMeta(key)

  if (key === 'no_travel') {
    return {
      radius: 8.5,
      fillColor: meta.hex,
      fillOpacity: 1,
      color: '#111827',
      weight: 3,
      dashArray: undefined,
    }
  }
  if (key === 'severe') {
    return {
      radius: 7.5,
      fillColor: meta.hex,
      fillOpacity: 0.95,
      color: '#7f1d1d',
      weight: 2.5,
      dashArray: undefined,
    }
  }
  if (key === 'high') {
    return {
      radius: 6,
      fillColor: meta.hex,
      fillOpacity: 0.95,
      color: '#ffffff',
      weight: 1.5,
      dashArray: undefined,
    }
  }
  if (key === 'moderate') {
    return {
      radius: 5.5,
      fillColor: meta.hex,
      fillOpacity: 0.9,
      color: '#ffffff',
      weight: 1.5,
      dashArray: undefined,
    }
  }
  if (key === 'low') {
    return {
      radius: 5,
      fillColor: meta.hex,
      fillOpacity: 0.9,
      color: '#ffffff',
      weight: 1.5,
      dashArray: undefined,
    }
  }
  // unknown (null or 'unknown')
  return {
    radius: 6,
    fillColor: meta.hex,
    fillOpacity: 0.75,
    color: '#0f172a',
    weight: 2,
    dashArray: '3 2',
  }
}

/**
 * Return smaller, semi-transparent CircleMarker style for non-selected route checkpoints.
 */
export function getDimmedCheckpointMarkerStyle(level) {
  const key = level || 'unknown'
  const meta = getRiskMeta(key)
  return {
    radius: 3,
    fillColor: meta.hex,
    fillOpacity: 0.6,
    opacity: 0.6,
    color: key === 'unknown' ? '#0f172a' : '#ffffff',
    weight: 1,
    dashArray: key === 'unknown' ? '2 2' : undefined,
  }
}

/**
 * Thin checkpoints to at most maxCount using evenly spaced indices, always keeping first and last.
 */
export function thinCheckpoints(checkpoints, maxCount = 60) {
  if (!Array.isArray(checkpoints) || checkpoints.length === 0) return []
  if (maxCount <= 0) return []
  if (checkpoints.length <= maxCount) return checkpoints
  if (maxCount === 1) return [checkpoints[0]]

  const lastIdx = checkpoints.length - 1
  const result = []
  for (let i = 0; i < maxCount; i += 1) {
    const idx = Math.round((i * lastIdx) / (maxCount - 1))
    result.push(checkpoints[idx])
  }
  return result
}

/**
 * Format sticky hover tooltip text for a route line: "#N via ... · X mi · Yh Zm · worst level".
 */
export function formatRouteTooltip(route) {
  if (!route) return ''
  const rank = route.rank ?? '?'
  const summary = (formatRouteSummary(route.summary) || route.summary || 'Route').trim()
  const viaSummary = /^via\b/i.test(summary) ? summary : `via ${summary}`
  const miles = formatMiles(route.distance_mi)
  const duration = formatDuration(route.duration_min)
  const worstLabel = getRiskMeta(route.metrics?.worst_level).label
  return `#${rank} ${viaSummary} · ${miles} · ${duration} · ${worstLabel}`
}
