const BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')
const ANALYZE_TIMEOUT_MS = 60_000

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'network_error', detail = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

function formatDetail(detail) {
  if (!detail) return null
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map(formatDetail).filter(Boolean).join('; ')
  if (typeof detail === 'object') {
    return Object.entries(detail)
      .map(([k, v]) => `${k}: ${formatDetail(v)}`)
      .join('; ')
  }
  return String(detail)
}

export async function fetchGeocode(query, externalSignal) {
  const url = `${BASE_URL}/api/geocode/?q=${encodeURIComponent(query)}`
  let resp
  try {
    resp = await fetch(url, { signal: externalSignal })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new ApiError('Unable to reach the server for location search.', { code: 'network_error' })
  }
  const body = await resp.json().catch(() => ({}))
  if (!resp.ok) {
    throw new ApiError(formatDetail(body.detail) || 'Location search failed.', {
      status: resp.status,
      code: body.error || 'geocoding_error',
      detail: formatDetail(body.detail),
    })
  }
  return body.results || []
}

async function postJson(
  path,
  payload,
  defaultErrorMessage,
  externalSignal,
  { networkErrorMessage = 'Cannot connect to the backend server. Please check that it is running.' } = {}
) {
  const controller = new AbortController()
  let timedOut = false

  const onExternalAbort = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort()
    else externalSignal.addEventListener('abort', onExternalAbort, { once: true })
  }

  const timerId = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, ANALYZE_TIMEOUT_MS)

  try {
    const resp = await fetch(`${BASE_URL}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: controller.signal,
    })
    const body = await resp.json().catch(() => ({}))
    if (!resp.ok) {
      const detailText = formatDetail(body.detail)
      const fallbackMsg = `${defaultErrorMessage} (HTTP ${resp.status})`
      throw new ApiError(detailText || fallbackMsg, {
        status: resp.status,
        code: body.error || (resp.status === 400 ? 'validation_error' : 'upstream_error'),
        detail: detailText,
      })
    }
    return body
  } catch (err) {
    if (timedOut) {
      throw new ApiError('Request timed out after 60 seconds. Please try again.', {
        status: 504,
        code: 'timeout_error',
      })
    }
    if (err.name === 'AbortError') throw err
    if (err instanceof ApiError) throw err
    throw new ApiError(networkErrorMessage, { status: 0, code: 'network_error' })
  } finally {
    clearTimeout(timerId)
    if (externalSignal) externalSignal.removeEventListener('abort', onExternalAbort)
  }
}

export async function pingHealth(signal) {
  await fetch(`${BASE_URL}/api/health/`, { signal })
}

export async function postAnalyze(payload, externalSignal) {
  return postJson('/api/analyze/', payload, 'Route analysis failed', externalSignal)
}

export async function postHeatmap(payload, externalSignal) {
  return postJson('/api/heatmap/', payload, 'Weather heatmap failed to load', externalSignal, {
    networkErrorMessage: 'Weather heatmap failed to load (network error)',
  })
}
