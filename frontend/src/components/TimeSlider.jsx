import { useEffect, useMemo, useRef, useState } from 'react'
import { AlertCircle, Eye, EyeOff, Loader2, RotateCcw } from 'lucide-react'
import { formatHeatmapTimestamp } from '../lib/heatmapHelpers'

export default function TimeSlider({
  heatmapData,
  loading,
  error,
  visible,
  hourStore,
  onToggleVisible,
  onRetry,
}) {
  const [sliderValue, setSliderValue] = useState(() => hourStore?.getHour() ?? 0)
  const rafRef = useRef(null)
  const latestHourRef = useRef(sliderValue)

  useEffect(() => {
    if (!hourStore) return undefined
    const sync = (next) => {
      setSliderValue(next)
      latestHourRef.current = next
    }
    sync(hourStore.getHour())
    return hourStore.subscribe(sync)
  }, [hourStore])

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current)
      }
    }
  }, [])

  const maxHour = Math.max(0, (heatmapData?.hours ?? 49) - 1)
  const { timestampText, offsetText } = useMemo(
    () => formatHeatmapTimestamp(heatmapData?.start_time, sliderValue),
    [heatmapData?.start_time, sliderValue]
  )

  if (!loading && !error && !heatmapData) {
    return null
  }

  const handleChange = (e) => {
    const next = Number(e.target.value)
    setSliderValue(next)
    latestHourRef.current = next

    if (rafRef.current === null) {
      rafRef.current = requestAnimationFrame(() => {
        rafRef.current = null
        hourStore?.setHour(latestHourRef.current)
      })
    }
  }

  return (
    <div className="absolute bottom-[72px] sm:bottom-3 left-1/2 -translate-x-1/2 z-[1000] w-[calc(100%-1.5rem)] max-w-md pointer-events-auto">
      <div className="bg-white/95 backdrop-blur-sm border border-slate-200 rounded-xl shadow-lg px-3.5 py-2.5 text-xs text-slate-800">
        {loading && (
          <div className="flex items-center justify-center gap-2 py-0.5 text-slate-600 font-medium">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600" />
            <span>Loading weather heatmap…</span>
          </div>
        )}

        {!loading && error && (
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-red-700 min-w-0">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span className="truncate" title={error.message}>
                {error.message || 'Heatmap unavailable.'}
              </span>
            </div>
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 font-semibold shrink-0 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            >
              <RotateCcw className="w-3 h-3" />
              Retry
            </button>
          </div>
        )}

        {!loading && !error && heatmapData && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="font-semibold text-slate-900 truncate">{timestampText}</span>
                <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-mono text-[11px] font-semibold shrink-0">
                  {offsetText}
                </span>
              </div>

              <button
                type="button"
                onClick={onToggleVisible}
                aria-pressed={visible}
                className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold border shrink-0 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                  visible
                    ? 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'
                    : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                }`}
              >
                {visible ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                <span>{visible ? 'Heatmap On' : 'Heatmap Off'}</span>
              </button>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-[10px] font-mono text-slate-500 shrink-0">+0h</span>
              <input
                type="range"
                min={0}
                max={maxHour}
                step={1}
                value={sliderValue}
                onChange={handleChange}
                aria-label="Forecast hour offset"
                className="w-full h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-blue-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
              />
              <span className="text-[10px] font-mono text-slate-500 shrink-0">+{maxHour}h</span>
            </div>

            {heatmapData.unavailable_points > 0 && (
              <p className="text-[10px] text-amber-700">
                {heatmapData.unavailable_points} corridor{' '}
                {heatmapData.unavailable_points === 1 ? 'point' : 'points'} had unavailable weather.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
