/**
 * Normalize a geocode query string for session cache lookup.
 */
export function normalizeGeocodeKey(query) {
  return String(query || '').trim().toLowerCase()
}

/**
 * Create a bounded in-memory session cache for geocode results keyed by
 * lowercase trimmed query string.
 */
export function createGeocodeCache(maxEntries = 100) {
  const store = new Map()

  const get = (query) => {
    const key = normalizeGeocodeKey(query)
    if (!key) return undefined
    return store.get(key)
  }

  const set = (query, results) => {
    const key = normalizeGeocodeKey(query)
    if (!key || !Array.isArray(results)) return
    if (store.has(key)) {
      store.delete(key)
    } else if (store.size >= maxEntries) {
      const oldestKey = store.keys().next().value
      if (oldestKey !== undefined) store.delete(oldestKey)
    }
    store.set(key, results)
  }

  const clear = () => store.clear()
  const size = () => store.size

  return { get, set, clear, size }
}

export const geocodeSessionCache = createGeocodeCache()
