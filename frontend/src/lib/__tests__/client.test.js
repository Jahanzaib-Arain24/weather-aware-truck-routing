import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, postHeatmap } from '../../api/client'

describe('postHeatmap error messages', () => {
  const originalFetch = globalThis.fetch

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  it('includes HTTP status on non-JSON error responses like 404', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: () => Promise.reject(new Error('invalid json')),
    })

    await expect(postHeatmap({ routes: [], load_lb: 42000 })).rejects.toMatchObject({
      name: 'ApiError',
      status: 404,
      message: 'Weather heatmap failed to load (HTTP 404)',
    })
  })

  it('reports (network error) when fetch rejects with TypeError', async () => {
    globalThis.fetch = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))

    try {
      await postHeatmap({ routes: [], load_lb: 42000 })
      expect.unreachable('should have thrown')
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError)
      expect(err.message).toBe('Weather heatmap failed to load (network error)')
    }
  })
})
