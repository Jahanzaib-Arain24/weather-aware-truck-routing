import { memo, useMemo } from 'react'
import L from 'leaflet'
import { CircleMarker, Popup } from 'react-leaflet'
import { formatLocalDateTime, getDeviceTimezoneName } from '../lib/format'
import { getCheckpointMarkerStyle, getDimmedCheckpointMarkerStyle, MAP_PANES } from '../lib/mapHelpers'
import { getRiskMeta } from '../lib/riskColors'

const CheckpointMarker = memo(function CheckpointMarker({ checkpoint, dimmed = false }) {
  const level = checkpoint.risk?.level ?? null
  const reason = checkpoint.risk?.reason
  const isUnknown = level === null || checkpoint.weather_unavailable
  const meta = getRiskMeta(level)

  const center = useMemo(() => [checkpoint.lat, checkpoint.lng], [checkpoint.lat, checkpoint.lng])
  const { radius, ...pathOptions } = useMemo(
    () => (dimmed ? getDimmedCheckpointMarkerStyle(level) : getCheckpointMarkerStyle(level)),
    [dimmed, level]
  )
  const tzName = useMemo(() => getDeviceTimezoneName(), [])
  const eventHandlers = useMemo(
    () => ({
      click: (e) => L.DomEvent.stopPropagation(e),
      dblclick: (e) => L.DomEvent.stopPropagation(e),
    }),
    []
  )

  const w = checkpoint.weather || {}

  return (
    <CircleMarker
      center={center}
      radius={radius}
      pathOptions={pathOptions}
      pane={MAP_PANES.checkpoints.name}
      bubblingMouseEvents={false}
      eventHandlers={eventHandlers}
    >
      <Popup minWidth={230} maxWidth={270} className="checkpoint-popup">
        <div className="text-xs text-slate-800 space-y-1.5 min-w-[230px] max-w-[250px] break-words whitespace-normal">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-slate-900">Mile {Math.round(checkpoint.mile)}</span>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${meta.bgClass} ${meta.textClass} ${meta.borderClass}`}
            >
              {meta.label}
            </span>
          </div>

          <p className="text-[11px] text-slate-600 leading-tight line-clamp-2">
            ETA: {formatLocalDateTime(checkpoint.eta)} ({tzName})
          </p>

          {isUnknown ? (
            <p className="text-[11px] font-medium text-slate-700">Weather unavailable</p>
          ) : (
            <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-[11px] pt-1 border-t border-slate-100">
              <span className="whitespace-nowrap">Wind: {w.wind_mph ?? '—'} mph</span>
              <span className="whitespace-nowrap">Gust: {w.gust_mph ?? '—'} mph</span>
              <span className="whitespace-nowrap">Rain: {w.rain_in_hr ?? '—'} in/hr</span>
              <span className="whitespace-nowrap">Snow: {w.snow_in_hr ?? '—'} in/hr</span>
            </div>
          )}

          {reason && (
            <p className="text-[11px] text-slate-700 pt-1 border-t border-slate-100 leading-snug break-words whitespace-normal">
              {reason}
            </p>
          )}

          {checkpoint.forecast_extrapolated && (
            <p className="text-[10px] text-amber-700 font-medium">
              Forecast extrapolated beyond 7 days
            </p>
          )}
        </div>
      </Popup>
    </CircleMarker>
  )
})

export default CheckpointMarker
