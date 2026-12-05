import { describe, expect, it } from 'vitest'
import { createGeocodeCache, normalizeGeocodeKey } from '../geocodeCache'

describe('normalizeGeocodeKey', () => {
  it('trims whitespace and lowercases queries', () => {
    expect(normalizeGeocodeKey('  Chicago, IL  ')).toBe('chicago, il')
    expect(normalizeGeocodeKey('DENVER')).toBe('denver')
    expect(normalizeGeocodeKey('')).toBe('')
  })
})

describe('createGeocodeCache', () => {
  it('returns undefined on miss and cached results on case-insensitive trimmed hit', () => {
    const cache = createGeocodeCache()
    expect(cache.get('chicago')).toBeUndefined()

    const items = [{ label: 'Chicago, IL', lat: 41.88, lng: -87.63 }]
    cache.set('  Chicago ', items)

    expect(cache.get('chicago')).toEqual(items)
    expect(cache.get('CHICAGO  ')).toEqual(items)
    expect(cache.size()).toBe(1)
  })

  it('evicts the oldest entry when maxEntries is exceeded', () => {
    const cache = createGeocodeCache(2)
    cache.set('alpha', [{ label: 'Alpha' }])
    cache.set('beta', [{ label: 'Beta' }])
    cache.set('gamma', [{ label: 'Gamma' }])

    expect(cache.size()).toBe(2)
    expect(cache.get('alpha')).toBeUndefined()
    expect(cache.get('beta')).toEqual([{ label: 'Beta' }])
    expect(cache.get('gamma')).toEqual([{ label: 'Gamma' }])
  })
})
