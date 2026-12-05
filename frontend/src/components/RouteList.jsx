import { useState } from 'react'
import { AlertTriangle, ChevronDown, ChevronUp, Info } from 'lucide-react'
import RouteCard from './RouteCard'
import { getRouteColor } from '../lib/mapHelpers'

export default function RouteList({ data, selectedRouteId, onSelectRoute }) {
  const [warningsOpen, setWarningsOpen] = useState(true)
  const routes = data?.routes || []
  if (!routes.length) return null

  const fastestRoute = routes.reduce(
    (best, cur) => (cur.duration_min < best.duration_min ? cur : best),
    routes[0]
  )
  const warnings = data.warnings || []
  const allNoTravel = warnings.some((w) => w.toLowerCase().includes('do not travel on any route'))

  return (
    <div className="space-y-3">
      {warnings.length > 0 && (
        <div
          className={`rounded-xl border p-3 text-xs ${
            allNoTravel
              ? 'bg-red-50 border-red-300 text-red-900'
              : 'bg-amber-50 border-amber-200 text-amber-900'
          }`}
        >
          <button
            type="button"
            aria-expanded={warningsOpen}
            onClick={() => setWarningsOpen((v) => !v)}
            className="w-full flex items-center justify-between font-semibold rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-600"
          >
            <span className="inline-flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              {allNoTravel
                ? 'Do not travel on any route at this time'
                : `${warnings.length} route warning${warnings.length > 1 ? 's' : ''}`}
            </span>
            {warningsOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </button>
          {warningsOpen && (
            <ul className="mt-2 space-y-1 list-disc list-inside opacity-90">
              {warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {data.explanation && (
        <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 text-xs text-emerald-950 leading-relaxed">
          {data.explanation}
        </div>
      )}

      {data.routes_returned < 3 && (
        <p className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
          <Info className="w-3.5 h-3.5" />
          Provider returned {data.routes_returned} route{data.routes_returned === 1 ? '' : 's'}.
        </p>
      )}

      <div className="space-y-2.5">
        {routes.map((route, idx) => (
          <RouteCard
            key={route.id}
            route={route}
            routeColor={getRouteColor(idx)}
            fastestRoute={fastestRoute}
            selected={selectedRouteId === route.id}
            onSelect={onSelectRoute}
          />
        ))}
      </div>
    </div>
  )
}
