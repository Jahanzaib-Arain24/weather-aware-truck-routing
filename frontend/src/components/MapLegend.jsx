import { useState } from 'react'
import { ChevronDown, ChevronUp, Layers } from 'lucide-react'
import { formatRouteSummary } from '../lib/format'
import { getRouteColor } from '../lib/mapHelpers'
import { RISK_LEVELS } from '../lib/riskColors'

const RISK_ORDER = ['low', 'moderate', 'high', 'severe', 'no_travel', 'unknown']

export default function MapLegend({ routes = [] }) {
  const [open, setOpen] = useState(false)

  return (
    <div className="absolute top-3 right-3 sm:top-auto sm:right-auto sm:bottom-3 sm:left-3 z-[1000] pointer-events-auto max-w-[calc(100%-16px)] sm:max-w-[230px] max-h-[60%] sm:max-h-none flex flex-col">
      <div className="bg-white/95 backdrop-blur-sm border border-slate-200 rounded-xl shadow-md text-[11px] text-slate-700 max-w-[230px] flex flex-col min-h-0">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="shrink-0 w-full px-3 py-1.5 flex items-center justify-between gap-2 font-semibold text-slate-800 rounded-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          aria-expanded={open}
        >
          <span className="inline-flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5 text-slate-500" />
            Legend
          </span>
          {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronUp className="w-3.5 h-3.5" />}
        </button>

        {open && (
          <div className="px-3 pb-2.5 pt-1 border-t border-slate-100 space-y-2 overflow-y-auto">
            {routes.length > 0 && (
              <div className="space-y-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Routes
                </p>
                {routes.map((route, idx) => (
                  <div key={route.id} className="flex items-center gap-1.5 min-w-0">
                    <span
                      className="w-3 h-1 rounded-full shrink-0"
                      style={{ backgroundColor: getRouteColor(idx) }}
                    />
                    <span className="truncate">
                      #{route.rank} {formatRouteSummary(route.summary) || route.summary}
                    </span>
                  </div>
                ))}
              </div>
            )}

            <div className="space-y-1">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Checkpoint Risk
              </p>
              <div className="grid grid-cols-2 gap-x-2 gap-y-1">
                {RISK_ORDER.map((key) => {
                  const meta = RISK_LEVELS[key]
                  return (
                    <div key={key} className="flex items-center gap-1.5">
                      <span
                        className={`w-2.5 h-2.5 rounded-full shrink-0 ${meta.dotClass} ${
                          key === 'unknown' ? 'border border-dashed border-slate-900' : ''
                        }`}
                      />
                      <span>{meta.label}</span>
                    </div>
                  )
                })}
              </div>
            </div>

            <p className="text-[10px] text-slate-500 pt-1 border-t border-slate-100 leading-snug">
              Heatmap highlights elevated risk; clear areas are low risk
            </p>
          </div>
        )}
      </div>
    </div>
  )
}
