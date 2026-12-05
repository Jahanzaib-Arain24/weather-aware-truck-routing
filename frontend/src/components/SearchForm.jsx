import { useState } from 'react'
import { Navigation } from 'lucide-react'
import PlaceAutocomplete from './PlaceAutocomplete'
import {
  getDeviceTimezoneName,
  getTomorrow8amLocalValue,
  localInputToTzIso,
} from '../lib/format'

const LOAD_PRESETS = [
  { label: '10k', value: 10000 },
  { label: '30k', value: 30000 },
  { label: '42k', value: 42000 },
  { label: '80k', value: 80000 },
]
const INTERVALS = [10, 25, 50]

export default function SearchForm({ onSubmit, loading, serverError }) {
  const [origin, setOrigin] = useState(null)
  const [destination, setDestination] = useState(null)
  const [departureLocal, setDepartureLocal] = useState(() => getTomorrow8amLocalValue())
  const [loadLb, setLoadLb] = useState('42000')
  const [intervalMiles, setIntervalMiles] = useState(25)
  const [errors, setErrors] = useState({})

  const tzName = getDeviceTimezoneName()

  const validate = () => {
    const next = {}
    if (!origin) next.origin = 'Select a place from the list'
    if (!destination) next.destination = 'Select a place from the list'
    if (
      origin &&
      destination &&
      Math.abs(origin.lat - destination.lat) < 0.01 &&
      Math.abs(origin.lng - destination.lng) < 0.01
    ) {
      next.destination = 'Origin and destination must be different'
    }

    const loadNum = Number(loadLb)
    if (loadLb === '' || Number.isNaN(loadNum) || loadNum < 0 || loadNum > 80000) {
      next.load = 'Load weight must be between 0 and 80,000 lb'
    }

    if (!departureLocal) {
      next.departure = 'Select a departure date and time'
    } else {
      const parsed = new Date(departureLocal)
      if (Number.isNaN(parsed.getTime())) {
        next.departure = 'Invalid departure date and time'
      } else if (parsed.getTime() < Date.now() - 60 * 60 * 1000) {
        next.departure = 'Departure cannot be more than 1 hour in the past'
      } else if (parsed.getTime() > Date.now() + 7 * 24 * 60 * 60 * 1000) {
        next.departure = 'Departure cannot be more than 7 days in the future'
      }
    }

    setErrors(next)
    return Object.keys(next).length === 0
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    if (loading || !validate()) return

    onSubmit({
      origin,
      destination,
      departure_time: localInputToTzIso(departureLocal),
      load_lb: Number(loadLb),
      interval_miles: intervalMiles,
    })
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      <PlaceAutocomplete
        label="Origin (US)"
        placeholder="e.g. Chicago, IL"
        value={origin}
        onSelect={(item) => {
          setOrigin(item)
          setErrors((prev) => ({ ...prev, origin: undefined }))
        }}
        error={errors.origin}
      />

      <PlaceAutocomplete
        label="Destination (US)"
        placeholder="e.g. Denver, CO"
        value={destination}
        onSelect={(item) => {
          setDestination(item)
          setErrors((prev) => ({ ...prev, destination: undefined }))
        }}
        error={errors.destination}
      />

      <div>
        <label htmlFor="departure-input" className="block text-xs font-medium text-slate-700 mb-1">
          Departure Date &amp; Time
        </label>
        <input
          id="departure-input"
          type="datetime-local"
          value={departureLocal}
          onChange={(e) => {
            setDepartureLocal(e.target.value)
            setErrors((prev) => ({ ...prev, departure: undefined }))
          }}
          className={`w-full px-3 py-2 text-sm bg-white border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 ${
            errors.departure ? 'border-red-400' : 'border-slate-300'
          }`}
        />
        <p className="mt-1 text-[11px] text-slate-500">Your device time zone: {tzName}</p>
        {errors.departure && <p className="mt-0.5 text-xs text-red-600">{errors.departure}</p>}
      </div>

      <div>
        <label htmlFor="load-input" className="block text-xs font-medium text-slate-700 mb-1">
          Load Weight (lb)
        </label>
        <input
          id="load-input"
          type="number"
          min={0}
          max={80000}
          step={500}
          value={loadLb}
          onChange={(e) => {
            setLoadLb(e.target.value)
            setErrors((prev) => ({ ...prev, load: undefined }))
          }}
          className={`w-full px-3 py-2 text-sm bg-white border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 ${
            errors.load ? 'border-red-400' : 'border-slate-300'
          }`}
        />
        <div role="group" aria-label="Load weight presets" className="mt-1.5 flex gap-1.5">
          {LOAD_PRESETS.map((p) => {
            const active = Number(loadLb) === p.value
            return (
              <button
                key={p.value}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  setLoadLb(String(p.value))
                  setErrors((prev) => ({ ...prev, load: undefined }))
                }}
                className={`flex-1 py-1 text-xs font-medium rounded-md border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                  active
                    ? 'bg-blue-50 border-blue-400 text-blue-700'
                    : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                {p.label}
              </button>
            )
          })}
        </div>
        {errors.load && <p className="mt-1 text-xs text-red-600">{errors.load}</p>}
      </div>

      <div>
        <span className="block text-xs font-medium text-slate-700 mb-1">
          Weather Sampling Interval
        </span>
        <div
          role="group"
          aria-label="Weather sampling interval"
          className="grid grid-cols-3 gap-1 bg-slate-100 p-1 rounded-lg"
        >
          {INTERVALS.map((mi) => (
            <button
              key={mi}
              type="button"
              aria-pressed={intervalMiles === mi}
              onClick={() => setIntervalMiles(mi)}
              className={`py-1.5 text-xs font-medium rounded-md transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                intervalMiles === mi
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {mi} mi
            </button>
          ))}
        </div>
      </div>

      {serverError?.code === 'validation_error' && serverError.detail && (
        <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">
          {serverError.detail}
        </div>
      )}

      <button
        type="submit"
        disabled={loading}
        className="w-full py-2.5 px-4 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white text-sm font-semibold rounded-lg shadow-sm transition-colors flex items-center justify-center gap-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
      >
        <Navigation className="w-4 h-4" />
        <span>{loading ? 'Analyzing…' : 'Find safest route'}</span>
      </button>
    </form>
  )
}
