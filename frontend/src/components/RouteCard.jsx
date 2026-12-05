import { AlertCircle, CheckCircle2, Clock } from 'lucide-react'
import RiskBadge from './RiskBadge'
import { formatDuration, formatLocalDateTime, formatMiles, formatRouteSummary } from '../lib/format'

export default function RouteCard({ route, routeColor, fastestRoute, selected, onSelect }) {
  const m = route.metrics
  const isFastest = fastestRoute && route.id === fastestRoute.id
  const summary = formatRouteSummary(route.summary) || route.summary

  let compareText = 'Fastest'
  if (!isFastest && fastestRoute) {
    const diffMin = Math.round(route.duration_min - fastestRoute.duration_min)
    const timePart = diffMin > 0 ? `+${formatDuration(diffMin)}` : 'Same time'
    compareText = `vs fastest: ${timePart}, ${formatMiles(m.severe_miles)} severe`
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onSelect(route.id)
    }
  }

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onSelect(route.id)}
      onKeyDown={handleKeyDown}
      aria-pressed={selected}
      className={`p-3.5 rounded-xl border bg-white cursor-pointer transition-all focus:outline-none focus:ring-2 focus:ring-blue-500 ${
        selected
          ? 'border-blue-600 ring-1 ring-blue-600 shadow-sm'
          : 'border-slate-200 hover:border-slate-300'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 flex-wrap">
            {routeColor && (
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ backgroundColor: routeColor }}
                aria-hidden="true"
              />
            )}
            <span className="text-xs font-semibold text-slate-500">#{route.rank}</span>
            {route.recommended && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                <CheckCircle2 className="w-3 h-3" />
                Recommended
              </span>
            )}
            {m.unknown_miles > 0 && (
              <span
                title={`Weather unavailable for ${m.unknown_miles} mi`}
                aria-label={`Weather unavailable for ${m.unknown_miles} mi`}
                className="inline-flex items-center text-amber-600"
              >
                <AlertCircle className="w-3.5 h-3.5" aria-hidden="true" />
              </span>
            )}
          </div>
          <h3 className="mt-1 text-sm font-semibold text-slate-900 truncate">{summary}</h3>
        </div>
        <RiskBadge level={m.worst_level} />
      </div>

      <div className="mt-2.5 flex items-center gap-3 text-xs text-slate-700">
        <span className="font-medium">{formatMiles(route.distance_mi)}</span>
        <span>·</span>
        <span className="inline-flex items-center gap-1 font-medium">
          <Clock className="w-3.5 h-3.5 text-slate-400" />
          {formatDuration(route.duration_min)}
        </span>
      </div>

      <p className="mt-1 text-[11px] text-slate-500">
        ETA: {formatLocalDateTime(route.arrival_time)}
      </p>

      <div className="mt-2.5 pt-2.5 border-t border-slate-100 grid grid-cols-4 gap-1.5 text-[11px]">
        <div>
          <span className="text-slate-500 block">Severe</span>
          <span className="font-semibold text-slate-800">{formatMiles(m.severe_miles)}</span>
        </div>
        <div>
          <span className="text-slate-500 block">No Travel</span>
          <span className="font-semibold text-slate-800">{formatMiles(m.no_travel_miles)}</span>
        </div>
        <div>
          <span className="text-slate-500 block">High risk</span>
          <span className="font-semibold text-slate-800">{formatMiles(m.high_miles)}</span>
        </div>
        <div>
          <span className="text-slate-500 block">Avg risk</span>
          <span className="font-semibold text-slate-800">
            {m.avg_risk !== null ? `${m.avg_risk.toFixed(2)} / 5` : '—'}
          </span>
        </div>
      </div>

      <div className="mt-2 pt-2 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-500">
        <span>{compareText}</span>
      </div>
    </div>
  )
}
