import { useEffect, useId, useRef, useState } from 'react'
import { Loader2, MapPin } from 'lucide-react'
import { fetchGeocode } from '../api/client'
import { geocodeSessionCache } from '../lib/geocodeCache'

export default function PlaceAutocomplete({
  label,
  placeholder,
  value,
  onSelect,
  error,
}) {
  const inputId = useId()
  const listboxId = useId()
  const [query, setQuery] = useState(value?.label || '')
  const [results, setResults] = useState([])
  const [open, setOpen] = useState(false)
  const [searching, setSearching] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const [searchError, setSearchError] = useState(null)

  const skipNextFetchRef = useRef(false)
  const wrapperRef = useRef(null)

  useEffect(() => {
    if (value?.label && value.label !== query) {
      skipNextFetchRef.current = true
      setQuery(value.label)
    }
  }, [value])

  useEffect(() => {
    const trimmed = query.trim()
    if (skipNextFetchRef.current) {
      skipNextFetchRef.current = false
      return
    }
    if (trimmed.length < 2) {
      setResults([])
      setOpen(false)
      setSearching(false)
      setSearchError(null)
      return
    }

    const cached = geocodeSessionCache.get(trimmed)
    if (cached !== undefined) {
      setResults(cached)
      setOpen(true)
      setActiveIndex(cached.length > 0 ? 0 : -1)
      setSearching(false)
      setSearchError(null)
      return
    }

    const controller = new AbortController()
    const timer = setTimeout(async () => {
      setSearching(true)
      setSearchError(null)
      try {
        const matches = await fetchGeocode(trimmed, controller.signal)
        geocodeSessionCache.set(trimmed, matches)
        setResults(matches)
        setOpen(true)
        setActiveIndex(matches.length > 0 ? 0 : -1)
      } catch (err) {
        if (err.name !== 'AbortError') {
          setSearchError(err.message || 'Search failed')
          setResults([])
          setOpen(true)
        }
      } finally {
        setSearching(false)
      }
    }, 300)

    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  useEffect(() => {
    const onDocClick = (e) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [])

  const handleChoose = (item) => {
    skipNextFetchRef.current = true
    setQuery(item.label)
    setOpen(false)
    setActiveIndex(-1)
    onSelect(item)
  }

  const handleInputChange = (e) => {
    const next = e.target.value
    setQuery(next)
    if (value) onSelect(null)
  }

  const handleKeyDown = (e) => {
    if (!open) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIndex((prev) => (results.length ? (prev + 1) % results.length : -1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIndex((prev) =>
        results.length ? (prev - 1 + results.length) % results.length : -1
      )
    } else if (e.key === 'Enter' && activeIndex >= 0 && results[activeIndex]) {
      e.preventDefault()
      handleChoose(results[activeIndex])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div ref={wrapperRef} className="relative">
      <label htmlFor={inputId} className="block text-xs font-medium text-slate-700 mb-1">
        {label}
      </label>
      <div className="relative">
        <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
        <input
          id={inputId}
          type="text"
          role="combobox"
          aria-expanded={open}
          aria-controls={listboxId}
          aria-autocomplete="list"
          aria-activedescendant={
            activeIndex >= 0 ? `${listboxId}-opt-${activeIndex}` : undefined
          }
          value={query}
          onChange={handleInputChange}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          autoComplete="off"
          className={`w-full pl-9 pr-8 py-2 text-sm bg-white border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 ${
            error ? 'border-red-400' : 'border-slate-300'
          }`}
        />
        {searching && (
          <Loader2 className="w-4 h-4 text-blue-600 animate-spin absolute right-2.5 top-1/2 -translate-y-1/2" />
        )}
      </div>

      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}

      {open && (
        <ul
          id={listboxId}
          role="listbox"
          className="absolute z-30 mt-1 w-full bg-white border border-slate-200 rounded-lg shadow-lg max-h-56 overflow-y-auto py-1 text-sm"
        >
          {searching && (
            <li className="px-3 py-2 text-slate-500 text-xs">Searching US locations…</li>
          )}
          {!searching && searchError && (
            <li className="px-3 py-2 text-red-600 text-xs">{searchError}</li>
          )}
          {!searching && !searchError && results.length === 0 && (
            <li className="px-3 py-2 text-slate-500 text-xs">No US places found</li>
          )}
          {!searching &&
            results.map((item, idx) => (
              <li
                key={`${item.lat}-${item.lng}-${idx}`}
                id={`${listboxId}-opt-${idx}`}
                role="option"
                aria-selected={idx === activeIndex}
                onMouseDown={(e) => {
                  e.preventDefault()
                  handleChoose(item)
                }}
                onMouseEnter={() => setActiveIndex(idx)}
                className={`px-3 py-2 cursor-pointer text-xs leading-snug ${
                  idx === activeIndex
                    ? 'bg-blue-50 text-blue-900 font-medium'
                    : 'text-slate-700 hover:bg-slate-50'
                }`}
              >
                {item.label}
              </li>
            ))}
        </ul>
      )}
    </div>
  )
}
