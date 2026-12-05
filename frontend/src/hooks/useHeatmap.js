import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, postHeatmap } from '../api/client'
import { buildHeatmapRequestPayload } from '../lib/heatmapHelpers'

/**
 * Framework-agnostic controller for fetching heatmap data with AbortController
 * cancellation and state callbacks. Used by `useHeatmap` and unit-tested directly.
 */
export function createHeatmapController(fetchFn, onState) {
  let activeController = null
  let lastArgs = null

  const cancel = ({ resetData = false } = {}) => {
    if (activeController) {
      activeController.abort()
      activeController = null
    }
    onState({
      loading: false,
      error: null,
      ...(resetData ? { data: null } : {}),
    })
  }

  const load = async (routes, loadLb) => {
    if (activeController) {
      activeController.abort()
    }
    const controller = new AbortController()
    activeController = controller
    lastArgs = { routes, loadLb }

    const payload = buildHeatmapRequestPayload(routes, loadLb)
    if (payload.routes.length === 0) {
      activeController = null
      onState({ data: null, loading: false, error: null })
      return null
    }

    onState({ data: null, loading: true, error: null })

    try {
      const result = await fetchFn(payload, controller.signal)
      if (!controller.signal.aborted) {
        onState({ data: result, loading: false, error: null, visible: true })
      }
      return result
    } catch (err) {
      if (err.name === 'AbortError' || controller.signal.aborted) {
        return null
      }
      const message =
        err instanceof ApiError
          ? err.message
          : 'Weather heatmap could not be loaded. Route results are still valid.'
      onState({
        loading: false,
        error: {
          message,
          code: err instanceof ApiError ? err.code : 'heatmap_error',
          status: err instanceof ApiError ? err.status : 0,
        },
      })
      return null
    } finally {
      if (activeController === controller) {
        activeController = null
      }
    }
  }

  const retry = () => {
    if (!lastArgs) return null
    return load(lastArgs.routes, lastArgs.loadLb)
  }

  return { load, cancel, retry }
}

export function useHeatmap() {
  const [heatmapData, setHeatmapData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [visible, setVisible] = useState(true)

  const controllerRef = useRef(null)
  if (!controllerRef.current) {
    controllerRef.current = createHeatmapController(postHeatmap, (patch) => {
      if ('data' in patch) setHeatmapData(patch.data)
      if ('loading' in patch) setLoading(patch.loading)
      if ('error' in patch) setError(patch.error)
      if ('visible' in patch) setVisible(patch.visible)
    })
  }

  const loadHeatmap = useCallback((routes, loadLb) => {
    return controllerRef.current.load(routes, loadLb)
  }, [])

  const clearHeatmap = useCallback(() => {
    controllerRef.current.cancel({ resetData: true })
  }, [])

  const retryHeatmap = useCallback(() => {
    return controllerRef.current.retry()
  }, [])

  const toggleVisible = useCallback(() => {
    setVisible((v) => !v)
  }, [])

  useEffect(() => {
    return () => {
      controllerRef.current?.cancel()
    }
  }, [])

  return {
    heatmapData,
    loading,
    error,
    visible,
    loadHeatmap,
    clearHeatmap,
    retryHeatmap,
    toggleVisible,
  }
}
