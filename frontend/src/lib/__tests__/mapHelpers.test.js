import { describe, expect, it } from 'vitest'
import {
  getAllRoutesBounds,
  getCheckpointMarkerStyle,
  getRouteColor,
  MAP_PANES,
  sortRoutesForDrawing,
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
})
