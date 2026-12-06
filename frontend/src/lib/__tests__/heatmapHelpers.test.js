import { describe, expect, it, vi } from 'vitest'
import {
  buildHeatmapRequestPayload,
  downsampleCoordinates,
  formatHeatmapTimestamp,
  getInitialHeatmapHourIndex,
  guardHeatLayerRedraw,
  reduceToMaxPerCell,
  toHeatLatLngs,
  zoomToHeatRadius,
} from '../heatmapHelpers'

describe('downsampleCoordinates', () => {
  it('returns rounded coordinates unchanged when length <= maxPoints', () => {
    const coords = [
      [-87.632362, 41.881953],
      [-90.123456, 41.555555],
    ]
    expect(downsampleCoordinates(coords, 600, 4)).toEqual([
      [-87.6324, 41.882],
      [-90.1235, 41.5556],
    ])
  })

  it('downsamples long routes to <= maxPoints while preserving exact first and last points', () => {
    const coords = Array.from({ length: 1500 }, (_, i) => [-87 - i * 0.01, 41 + i * 0.001])
    const sampled = downsampleCoordinates(coords, 600, 4)

    expect(sampled.length).toBeLessThanOrEqual(600)
    expect(sampled.length).toBeGreaterThan(2)
    expect(sampled[0]).toEqual([-87, 41])
    expect(sampled[sampled.length - 1]).toEqual([-101.99, 42.499])
  })

  it('skips malformed coordinate entries', () => {
    expect(downsampleCoordinates([null, [NaN, 40], [-88.12345, 41.98765]])).toEqual([
      [-88.1234, 41.9877],
    ])
  })
})

describe('buildHeatmapRequestPayload', () => {
  it('extracts up to 3 routes with downsampled coordinates and load_lb', () => {
    const routes = [
      { id: 'r1', geometry: { coordinates: [[-87, 41], [-88, 42]] } },
      { id: 'r2', geometry: { coordinates: [[-87, 41]] } }, // < 2 pts, filtered out
    ]
    expect(buildHeatmapRequestPayload(routes, 42000)).toEqual({
      routes: [{ id: 'r1', coordinates: [[-87, 41], [-88, 42]] }],
      load_lb: 42000,
    })
  })
})

describe('toHeatLatLngs', () => {
  it('converts points for a given hour, skipping null intensities and preserving order', () => {
    const points = [
      { lat: 41.8, lng: -87.6, intensity: [0.05, 0.55] },
      { lat: 41.9, lng: -88.0, intensity: [null, 0.8] },
      { lat: 42.0, lng: -89.0, intensity: [0.3, null] },
    ]

    expect(toHeatLatLngs(points, 0)).toEqual([
      [41.8, -87.6, 0.05],
      [42.0, -89.0, 0.3],
    ])
    expect(toHeatLatLngs(points, 1)).toEqual([
      [41.8, -87.6, 0.55],
      [41.9, -88.0, 0.8],
    ])
  })

  it('returns empty array for invalid hourIndex or missing points', () => {
    expect(toHeatLatLngs(null, 0)).toEqual([])
    expect(toHeatLatLngs([{ lat: 41, lng: -87, intensity: [0.1] }], -1)).toEqual([])
  })
})

describe('zoomToHeatRadius', () => {
  it('scales radius with zoom and clamps to [14, 42]', () => {
    expect(zoomToHeatRadius(2)).toBe(14)
    expect(zoomToHeatRadius(4)).toBe(18)
    expect(zoomToHeatRadius(8)).toBe(35)
    expect(zoomToHeatRadius(14)).toBe(42)
    expect(zoomToHeatRadius(NaN)).toBe(18)
  })
})

describe('formatHeatmapTimestamp', () => {
  it('adds hourOffset to startTimeIso and formats with timezone name and +Nh', () => {
    const res = formatHeatmapTimestamp('2026-12-05T08:00:00+00:00', 12, 'UTC')
    expect(res.offsetText).toBe('+12h')
    expect(res.timestampText).toContain('Dec 5')
    expect(res.timestampText).toContain('8:00 PM')
    expect(res.timestampText).toContain('UTC')
  })

  it('handles +0h and invalid dates gracefully', () => {
    const zero = formatHeatmapTimestamp('2026-12-05T08:00:00+00:00', 0, 'America/Chicago')
    expect(zero.offsetText).toBe('+0h')
    expect(zero.timestampText).toContain('Dec 5')

    expect(formatHeatmapTimestamp(null, 5)).toEqual({ timestampText: '—', offsetText: '+5h' })
  })
})

describe('reduceToMaxPerCell', () => {
  it('keeps only the max intensity when multiple points fall in the same cell (4x 0.30 -> 0.30)', () => {
    const pts = [
      [41.1, -87.1, 0.3],
      [41.15, -87.12, 0.3],
      [41.2, -87.2, 0.3],
      [41.22, -87.05, 0.3],
    ]
    const reduced = reduceToMaxPerCell(pts, 0.25)
    expect(reduced).toHaveLength(1)
    expect(reduced[0][2]).toBe(0.3)
  })

  it('keeps separate cells distinct and preserves severe (0.8) over moderate (0.3) in same cell', () => {
    const pts = [
      [41.1, -87.1, 0.3],
      [41.15, -87.15, 0.8],
      [41.18, -87.18, null],
      [42.5, -88.5, 0.3],
    ]
    const reduced = reduceToMaxPerCell(pts, 0.25)
    expect(reduced).toHaveLength(2)
    expect(reduced[0][2]).toBe(0.8)
    expect(reduced[1][2]).toBe(0.3)
  })
})

describe('guardHeatLayerRedraw', () => {
  it('skips original _redraw when _map is null and calls it when _map is present', () => {
    const origSpy = vi.fn()
    const layer = { _map: null, _frame: 123, _redraw: origSpy }
    guardHeatLayerRedraw(layer)

    layer._redraw()
    expect(origSpy).not.toHaveBeenCalled()
    expect(layer._frame).toBeNull()

    layer._map = { getSize: () => ({ x: 100, y: 100 }) }
    layer._redraw()
    expect(origSpy).toHaveBeenCalledTimes(1)
  })
})

describe('getInitialHeatmapHourIndex', () => {
  it('picks the nearest hour to departure_time when within 0..48h', () => {
    expect(
      getInitialHeatmapHourIndex('2026-12-05T08:00:00Z', '2026-12-05T19:35:00Z')
    ).toBe(12)
    expect(
      getInitialHeatmapHourIndex('2026-12-05T08:00:00Z', '2026-12-05T08:20:00Z')
    ).toBe(0)
    expect(
      getInitialHeatmapHourIndex('2026-12-05T08:00:00Z', '2026-12-07T08:00:00Z')
    ).toBe(48)
  })

  it('falls back to 0 when departure_time is outside 0..48h or invalid', () => {
    expect(
      getInitialHeatmapHourIndex('2026-12-05T08:00:00Z', '2026-12-05T06:00:00Z')
    ).toBe(0)
    expect(
      getInitialHeatmapHourIndex('2026-12-05T08:00:00Z', '2026-12-08T08:00:00Z')
    ).toBe(0)
    expect(getInitialHeatmapHourIndex('2026-12-05T08:00:00Z', null)).toBe(0)
  })

  it('maps 2026-12-07 08:00 Asia/Karachi (+05:00) against 2026-12-06T13:00:00+00:00 to index 14 and clamps out-of-range to 0', () => {
    const startTime = '2026-12-06T13:00:00+00:00'
    expect(getInitialHeatmapHourIndex(startTime, '2026-12-07T08:00:00+05:00')).toBe(14)
    // Before start_time -> falls back to 0
    expect(getInitialHeatmapHourIndex(startTime, '2026-12-06T12:00:00+00:00')).toBe(0)
    // Beyond 48h window -> falls back to 0
    expect(getInitialHeatmapHourIndex(startTime, '2026-12-08T14:00:00+00:00')).toBe(0)
  })
})
