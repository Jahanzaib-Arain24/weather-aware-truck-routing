import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, postAnalyze } from '../api/client'

export function useAnalyze() {
  const [data, setData] = useState(null)
  const [loadLb, setLoadLb] = useState(null)
  const [departureTime, setDepartureTime] = useState(null)
  const [loading, setLoading] = useState(false)
  const [loadingStep, setLoadingStep] = useState('')
  const [slowNotice, setSlowNotice] = useState(false)
  const [error, setError] = useState(null)

  const abortRef = useRef(null)
  const lastPayloadRef = useRef(null)

  const clearTimers = (stepTimer, slowTimer) => {
    if (stepTimer) clearTimeout(stepTimer)
    if (slowTimer) clearTimeout(slowTimer)
  }

  const analyze = useCallback(async (payload) => {
    if (abortRef.current) {
      abortRef.current.abort()
    }
    const controller = new AbortController()
    abortRef.current = controller
    lastPayloadRef.current = payload

    setLoading(true)
    setError(null)
    setSlowNotice(false)
    setLoadingStep('Finding routes…')

    const stepTimer = setTimeout(() => {
      setLoadingStep('Checking weather along checkpoints…')
    }, 2200)

    const slowTimer = setTimeout(() => {
      setSlowNotice(true)
    }, 25_000)

    try {
      const result = await postAnalyze(payload, controller.signal)
      if (!controller.signal.aborted) {
        setLoadLb(payload.load_lb)
        setDepartureTime(payload.departure_time)
        setData(result)
      }
      return result
    } catch (err) {
      if (err.name === 'AbortError') return null
      const formatted =
        err instanceof ApiError
          ? {
              code: err.code,
              status: err.status,
              message: err.message,
              detail: err.detail,
            }
          : {
              code: 'unknown_error',
              status: 0,
              message: 'An unexpected error occurred.',
              detail: null,
            }
      setError(formatted)
      return null
    } finally {
      clearTimers(stepTimer, slowTimer)
      if (abortRef.current === controller) {
        setLoading(false)
        setLoadingStep('')
        setSlowNotice(false)
      }
    }
  }, [])

  const retry = useCallback(() => {
    if (lastPayloadRef.current) {
      return analyze(lastPayloadRef.current)
    }
    return null
  }, [analyze])

  useEffect(() => {
    return () => {
      if (abortRef.current) abortRef.current.abort()
    }
  }, [])

  return { data, loadLb, departureTime, loading, loadingStep, slowNotice, error, analyze, retry }
}
