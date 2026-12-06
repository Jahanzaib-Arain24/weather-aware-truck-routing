import { describe, expect, it } from 'vitest'
import {
  formatRouteTooltip,
  getAllRoutesBounds,
  getCheckpointMarkerStyle,
  getDimmedCheckpointMarkerStyle,
  getRouteColor,
  MAP_PANES,
  sortRoutesForDrawing,
  thinCheckpoints,
  toLatLngPositions,
} from '../mapHelpers'
import { RISK_LEVELS } from '../riskColors'

describe('mapHelpers', () => {
  it('converts GeoJSON [lng, lat] coordinates to Leaflet [lat, lng] order', () => {
    const input = [
      [-87.632362, 41.881953],
      [-104.986109, 39.741681],
    ]
    expect(toLatLngPositions(input)).toEqual([
      [41.881953, -87.632362],
      [39.741681, -104.986109],
    ])
    expect(toLatLngPositions(null)).toEqual([])
  })

  it('assigns distinct colours to routes', () => {
    const c0 = getRouteColor(0)
    const c1 = getRouteColor(1)
    const c2 = getRouteColor(2)
    expect(new Set([c0, c1, c2]).size).toBe(3)
  })

  it('sorts routes so others draw first, then recommended, then selected last', () => {
    const routes = [
      { id: 'r1', recommended: true },
      { id: 'r2', recommended: false },
      { id: 'r3', recommended: false },
    ]
    const sorted = sortRoutesForDrawing(routes, 'r2')
    expect(sorted.map((r) => r.id)).toEqual(['r3', 'r1', 'r2'])
  })

  it('computes combined bounds across all routes', () => {
    const routes = [
      { geometry: { coordinates: [[-87.6, 41.8], [-95.0, 41.0]] } },
      { geometry: { coordinates: [[-104.9, 39.7]] } },
    ]
    expect(getAllRoutesBounds(routes)).toEqual([
      [39.7, -104.9],
      [41.8, -87.6],
    ])
    expect(getAllRoutesBounds([])).toBeNull()
  })

  it('returns distinct styles for all 6 risk states with distinct unknown outline', () => {
    const levels = ['low', 'moderate', 'high', 'severe', 'no_travel', null]
    const styles = levels.map((lvl) => getCheckpointMarkerStyle(lvl))

    expect(styles[0].fillColor).toBe(RISK_LEVELS.low.hex)
    expect(styles[1].fillColor).toBe(RISK_LEVELS.moderate.hex)
    expect(styles[2].fillColor).toBe(RISK_LEVELS.high.hex)
    expect(styles[3].fillColor).toBe(RISK_LEVELS.severe.hex)
    expect(styles[4].fillColor).toBe(RISK_LEVELS.no_travel.hex)
    expect(styles[5].fillColor).toBe(RISK_LEVELS.unknown.hex)

    // Severe and No Travel are larger with thicker outlines
    expect(styles[3].radius).toBeGreaterThan(styles[0].radius)
    expect(styles[4].radius).toBeGreaterThan(styles[3].radius)
    expect(styles[3].weight).toBeGreaterThan(styles[0].weight)
    expect(styles[4].weight).toBeGreaterThanOrEqual(styles[3].weight)

    // Unknown has a distinct dashed dark outline
    expect(styles[5].dashArray).toBeTruthy()
    expect(styles[5].color).not.toBe(styles[0].color)
  })

  it('orders map panes so checkpoints sit above route hit-lines and visible routes', () => {
    expect(MAP_PANES.hitLines.zIndex).toBeLessThan(MAP_PANES.routesOther.zIndex)
    expect(MAP_PANES.routesOther.zIndex).toBeLessThan(MAP_PANES.routesRecommended.zIndex)
    expect(MAP_PANES.routesRecommended.zIndex).toBeLessThan(MAP_PANES.routesSelected.zIndex)
    expect(MAP_PANES.routesSelected.zIndex).toBeLessThan(MAP_PANES.checkpoints.zIndex)
    expect(MAP_PANES.checkpoints.zIndex).toBeGreaterThan(MAP_PANES.hitLines.zIndex)
    expect(MAP_PANES.checkpoints.zIndex).toBeLessThan(MAP_PANES.endpoints.zIndex)
  })

  it('thins checkpoints to maxCount while always keeping first and last', () => {
    const small = [{ mile: 0 }, { mile: 10 }, { mile: 20 }]
    expect(thinCheckpoints(small, 60)).toEqual(small)
    expect(thinCheckpoints([], 60)).toEqual([])

    const large = Array.from({ length: 150 }, (_, i) => ({ mile: i * 10 }))
    const thinned = thinCheckpoints(large, 60)
    expect(thinned).toHaveLength(60)
    expect(thinned[0]).toEqual({ mile: 0 })
    expect(thinned[thinned.length - 1]).toEqual({ mile: 1490 })
  })

  it('returns smaller dimmed marker style with 0.6 opacity and risk color', () => {
    const highDimmed = getDimmedCheckpointMarkerStyle('high')
    expect(highDimmed.radius).toBe(3)
    expect(highDimmed.fillOpacity).toBe(0.6)
    expect(highDimmed.opacity).toBe(0.6)
    expect(highDimmed.fillColor).toBe(RISK_LEVELS.high.hex)

    const unknownDimmed = getDimmedCheckpointMarkerStyle(null)
    expect(unknownDimmed.radius).toBe(3)
    expect(unknownDimmed.dashArray).toBeTruthy()
  })

  it('formats route hover tooltip with rank, summary, distance, duration, and worst level', () => {
    const route = {
      rank: 2,
      summary: 'I 80 W / I 80 W, I 76 W',
      distance_mi: 1005.4,
      duration_min: 912,
      metrics: { worst_level: 'high' },
    }
    expect(formatRouteTooltip(route)).toBe('#2 via I 80 W, I 76 W · 1,005.4 mi · 15h 12m · High')
  })

  it('does not duplicate "via" when route summary already starts with "via"', () => {
    const route = {
      rank: 3,
      summary: 'via I 55 South, I 70 W',
      distance_mi: 980,
      duration_min: 890,
      metrics: { worst_level: 'moderate' },
    }
    expect(formatRouteTooltip(route)).toBe('#3 via I 55 South, I 70 W · 980 mi · 14h 50m · Moderate')
    expect(formatRouteTooltip({ ...route, summary: 'Via I 55 South' })).toBe(
      '#3 Via I 55 South · 980 mi · 14h 50m · Moderate'
    )
  })
})
