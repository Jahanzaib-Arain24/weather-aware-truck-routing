import { describe, expect, it, vi } from 'vitest'
import { createHeatmapController } from '../../hooks/useHeatmap'

describe('createHeatmapController', () => {
  const sampleRoutes = [
    { id: 'r1', geometry: { coordinates: [[-87.6, 41.8], [-88.6, 41.5]] } },
  ]

  it('aborts previous in-flight request and clears old data when a new load starts', async () => {
    const signals = []
    let resolveSecond
    const fetchFn = vi.fn((_, signal) => {
      signals.push(signal)
      if (signals.length === 1) {
        return new Promise(() => {}) // never resolves; will be aborted
      }
      return new Promise((resolve) => {
        resolveSecond = resolve
      })
    })

    const patches = []
    const controller = createHeatmapController(fetchFn, (p) => patches.push(p))

    controller.load(sampleRoutes, 40000)
    expect(signals[0].aborted).toBe(false)

    const secondPromise = controller.load(sampleRoutes, 50000)
    expect(signals[0].aborted).toBe(true)
    expect(patches[patches.length - 1]).toEqual({ data: null, loading: true, error: null })

    const fakeResult = { start_time: '2026-12-05T08:00:00+00:00', hours: 49, points: [] }
    resolveSecond(fakeResult)
    await secondPromise

    expect(patches[patches.length - 1]).toEqual({
      data: fakeResult,
      loading: false,
      error: null,
      visible: true,
    })
  })

  it('cancel({ resetData: true }) aborts active request and clears data', () => {
    const signals = []
    const fetchFn = vi.fn((_, signal) => {
      signals.push(signal)
      return new Promise(() => {})
    })
    const patches = []
    const controller = createHeatmapController(fetchFn, (p) => patches.push(p))

    controller.load(sampleRoutes, 40000)
    controller.cancel({ resetData: true })

    expect(signals[0].aborted).toBe(true)
    expect(patches[patches.length - 1]).toEqual({
      loading: false,
      error: null,
      data: null,
    })
  })
})
