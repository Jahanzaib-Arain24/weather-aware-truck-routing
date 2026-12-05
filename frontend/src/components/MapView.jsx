import { memo, useEffect, useMemo, useRef } from 'react'
import L from 'leaflet'
import { CircleMarker, MapContainer, Pane, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import CheckpointMarker from './CheckpointMarker'
import HeatmapLayer from './HeatmapLayer'
import MapLegend from './MapLegend'
import TimeSlider from './TimeSlider'
import { getInitialHeatmapHourIndex } from '../lib/heatmapHelpers'
import {
  formatRouteTooltip,
  getAllRoutesBounds,
  getRouteColor,
  MAP_PANES,
  sortRoutesForDrawing,
  thinCheckpoints,
  toLatLngPositions,
} from '../lib/mapHelpers'

const US_CENTER = [39.8283, -98.5795]
const US_ZOOM = 4
const TRANSPARENT_TILE_URL =
  'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'

function MapFitBounds({ data }) {
  const map = useMap()

  useEffect(() => {
    const routes = data?.routes
    if (!routes?.length) return
    const bounds = getAllRoutesBounds(routes)
    if (bounds) {
      map.fitBounds(bounds, { padding: [32, 32] })
    }
  }, [data, map])

  return null
}

function MapResizeObserver() {
  const map = useMap()

  useEffect(() => {
    const container = map.getContainer()
    if (!container || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => {
      map.invalidateSize()
    })
    observer.observe(container)
    return () => observer.disconnect()
  }, [map])

  return null
}

const RouteLayer = memo(function RouteLayer({
  routeId,
  positions,
  color,
  isSelected,
  isRecommended,
  tooltipText,
  onSelect,
}) {
  const pane = isSelected
    ? MAP_PANES.routesSelected.name
    : isRecommended
      ? MAP_PANES.routesRecommended.name
      : MAP_PANES.routesOther.name

  const visiblePathOptions = useMemo(
    () => ({
      color,
      weight: isSelected ? 5 : isRecommended ? 4.5 : 3.5,
      opacity: isSelected ? 1 : isRecommended ? 0.72 : 0.45,
    }),
    [color, isSelected, isRecommended]
  )

  const hitPathOptions = useMemo(
    () => ({
      color,
      weight: 12,
      opacity: 0,
    }),
    [color]
  )

  const eventHandlers = useMemo(
    () => ({
      click: (e) => {
        L.DomEvent.stopPropagation(e)
        onSelect(routeId)
      },
      dblclick: (e) => {
        L.DomEvent.stopPropagation(e)
      },
    }),
    [onSelect, routeId]
  )

  if (positions.length === 0) return null

  return (
    <>
      <Polyline
        positions={positions}
        pathOptions={visiblePathOptions}
        pane={pane}
        interactive={false}
      />
      <Polyline
        positions={positions}
        pathOptions={hitPathOptions}
        pane={MAP_PANES.hitLines.name}
        bubblingMouseEvents={false}
        eventHandlers={eventHandlers}
      >
        {tooltipText && (
          <Tooltip sticky interactive={false}>
            <span className="text-xs font-medium text-slate-800">{tooltipText}</span>
          </Tooltip>
        )}
      </Polyline>
    </>
  )
})

const ORIGIN_STYLE = {
  color: '#ffffff',
  fillColor: '#16a34a',
  fillOpacity: 1,
  weight: 2.5,
}

const DEST_STYLE = {
  color: '#ffffff',
  fillColor: '#dc2626',
  fillOpacity: 1,
  weight: 2.5,
}

function createHourStore() {
  let hour = 0
  const listeners = new Set()
  return {
    getHour: () => hour,
    setHour: (next) => {
      if (hour === next) return
      hour = next
      listeners.forEach((fn) => fn(next))
    },
    subscribe: (fn) => {
      listeners.add(fn)
      return () => listeners.delete(fn)
    },
  }
}

export default function MapView({
  data,
  selectedRouteId,
  onSelectRoute,
  heatmap,
  departureTime,
}) {
  const routes = data?.routes || []
  const hourStoreRef = useRef(null)
  if (!hourStoreRef.current) {
    hourStoreRef.current = createHourStore()
  }

  useEffect(() => {
    const maxHours = Math.max(0, (heatmap?.heatmapData?.hours ?? 49) - 1)
    const initial = getInitialHeatmapHourIndex(
      heatmap?.heatmapData?.start_time,
      departureTime,
      maxHours
    )
    hourStoreRef.current.setHour(initial)
  }, [heatmap?.heatmapData, departureTime])

  const routeMetaMap = useMemo(() => {
    const map = new Map()
    routes.forEach((route, idx) => {
      map.set(route.id, {
        color: getRouteColor(idx),
        positions: toLatLngPositions(route.geometry?.coordinates),
      })
    })
    return map
  }, [routes])

  const orderedRoutes = useMemo(
    () => sortRoutesForDrawing(routes, selectedRouteId),
    [routes, selectedRouteId]
  )

  const selectedRoute = useMemo(
    () => routes.find((r) => r.id === selectedRouteId) || routes[0] || null,
    [routes, selectedRouteId]
  )

  const endpoints = useMemo(() => {
    if (!selectedRoute) return null
    const positions = routeMetaMap.get(selectedRoute.id)?.positions || []
    if (positions.length < 2) return null
    return {
      origin: positions[0],
      destination: positions[positions.length - 1],
    }
  }, [selectedRoute, routeMetaMap])

  const checkpointGroups = useMemo(() => {
    const activeId = selectedRoute?.id
    const nonSelected = []
    for (const route of orderedRoutes) {
      if (route.id === activeId) continue
      const thinned = thinCheckpoints(route.checkpoints, 60)
      for (const cp of thinned) {
        nonSelected.push({ routeId: route.id, checkpoint: cp, dimmed: true })
      }
    }
    const selected = (selectedRoute?.checkpoints || []).map((cp) => ({
      routeId: activeId,
      checkpoint: cp,
      dimmed: false,
    }))
    return [...nonSelected, ...selected]
  }, [orderedRoutes, selectedRoute])

  return (
    <div className="relative w-full h-full">
      <MapContainer center={US_CENTER} zoom={US_ZOOM} className="w-full h-full z-0">
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | Weather data by <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo.com</a>'
          keepBuffer={4}
          errorTileUrl={TRANSPARENT_TILE_URL}
        />

        <Pane name={MAP_PANES.hitLines.name} style={{ zIndex: MAP_PANES.hitLines.zIndex }} />
        <Pane name={MAP_PANES.routesOther.name} style={{ zIndex: MAP_PANES.routesOther.zIndex }} />
        <Pane
          name={MAP_PANES.routesRecommended.name}
          style={{ zIndex: MAP_PANES.routesRecommended.zIndex }}
        />
        <Pane
          name={MAP_PANES.routesSelected.name}
          style={{ zIndex: MAP_PANES.routesSelected.zIndex }}
        />
        <Pane name={MAP_PANES.checkpoints.name} style={{ zIndex: MAP_PANES.checkpoints.zIndex }} />
        <Pane name={MAP_PANES.endpoints.name} style={{ zIndex: MAP_PANES.endpoints.zIndex }} />

        <MapFitBounds data={data} />
        <MapResizeObserver />

        <HeatmapLayer
          points={heatmap?.heatmapData?.points}
          hourStore={hourStoreRef.current}
          visible={Boolean(heatmap?.visible)}
        />

        {orderedRoutes.map((route) => {
          const meta = routeMetaMap.get(route.id)
          if (!meta) return null
          return (
            <RouteLayer
              key={route.id}
              routeId={route.id}
              positions={meta.positions}
              color={meta.color}
              isSelected={route.id === selectedRouteId}
              isRecommended={Boolean(route.recommended)}
              tooltipText={formatRouteTooltip(route)}
              onSelect={onSelectRoute}
            />
          )
        })}

        {checkpointGroups.map(({ routeId, checkpoint, dimmed }) => (
          <CheckpointMarker
            key={`${routeId}-${dimmed ? 'dim' : 'sel'}-${checkpoint.mile}`}
            checkpoint={checkpoint}
            dimmed={dimmed}
          />
        ))}

        {endpoints && (
          <>
            <CircleMarker
              center={endpoints.origin}
              radius={7}
              pathOptions={ORIGIN_STYLE}
              pane={MAP_PANES.endpoints.name}
              bubblingMouseEvents={false}
            >
              <Popup maxWidth={200}>
                <span className="text-xs font-semibold text-slate-900">Origin</span>
              </Popup>
            </CircleMarker>
            <CircleMarker
              center={endpoints.destination}
              radius={7}
              pathOptions={DEST_STYLE}
              pane={MAP_PANES.endpoints.name}
              bubblingMouseEvents={false}
            >
              <Popup maxWidth={200}>
                <span className="text-xs font-semibold text-slate-900">Destination</span>
              </Popup>
            </CircleMarker>
          </>
        )}
      </MapContainer>

      <MapLegend routes={routes} />
      <TimeSlider
        heatmapData={heatmap?.heatmapData}
        loading={Boolean(heatmap?.loading)}
        error={heatmap?.error}
        visible={Boolean(heatmap?.visible)}
        hourStore={hourStoreRef.current}
        onToggleVisible={heatmap?.toggleVisible}
        onRetry={heatmap?.retryHeatmap}
      />
    </div>
  )
}
