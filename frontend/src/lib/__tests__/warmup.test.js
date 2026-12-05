import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { startWarmup, WARMUP_DELAY_MS } from '../warmup'

describe('startWarmup', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('does not show banner when health check resolves before 4 seconds', async () => {
    let resolvePing
    const ping = vi.fn(() => new Promise((r) => { resolvePing = r }))
    const onSlowChange = vi.fn()

    startWarmup({ ping, onSlowChange })
    expect(ping).toHaveBeenCalledTimes(1)
    expect(ping.mock.calls[0][0]).toBeInstanceOf(AbortSignal)

    await vi.advanceTimersByTimeAsync(WARMUP_DELAY_MS - 500)
    expect(onSlowChange).not.toHaveBeenCalledWith(true)

    resolvePing()
    await vi.runAllTimersAsync()
    expect(onSlowChange).not.toHaveBeenCalledWith(true)
    expect(onSlowChange).toHaveBeenLastCalledWith(false)
  })

  it('shows banner after 4 seconds and hides it when health check finishes', async () => {
    let resolvePing
    const ping = vi.fn(() => new Promise((r) => { resolvePing = r }))
    const onSlowChange = vi.fn()

    startWarmup({ ping, onSlowChange })

    await vi.advanceTimersByTimeAsync(WARMUP_DELAY_MS)
    expect(onSlowChange).toHaveBeenCalledWith(true)

    resolvePing()
    await vi.runAllTimersAsync()
    expect(onSlowChange).toHaveBeenLastCalledWith(false)
  })

  it('silently ignores errors and hides banner if ping rejects', async () => {
    let rejectPing
    const ping = vi.fn(() => new Promise((_, rej) => { rejectPing = rej }))
    const onSlowChange = vi.fn()

    startWarmup({ ping, onSlowChange })
    await vi.advanceTimersByTimeAsync(WARMUP_DELAY_MS)
    expect(onSlowChange).toHaveBeenCalledWith(true)

    rejectPing(new Error('network failure'))
    await vi.runAllTimersAsync()
    expect(onSlowChange).toHaveBeenLastCalledWith(false)
  })
})
