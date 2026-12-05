import { useEffect, useRef, useState } from 'react'
import { useMap } from 'react-leaflet'
import L from '../lib/leafletGlobal'
import 'leaflet.heat'
import {
  guardHeatLayerRedraw,
  reduceToMaxPerCell,
  toHeatLatLngs,
  zoomToHeatRadius,
} from '../lib/heatmapHelpers'

const HEAT_GRADIENT = {
  0.2: '#22c55e',
  0.4: '#eab308',
  0.6: '#f97316',
  0.8: '#ef4444',
  1.0: '#7f1d1d',
}

function cancelPendingHeatFrame(layer) {
  if (!layer || !layer._frame) return
  if (typeof L.Util?.cancelAnimFrame === 'function') {
    L.Util.cancelAnimFrame(layer._frame)
  } else if (typeof cancelAnimationFrame === 'function') {
    cancelAnimationFrame(layer._frame)
  }
  layer._frame = null
}

export default function HeatmapLayer({ points, hourStore, visible }) {
  const map = useMap()
  const layerRef = useRef(null)
  const [hourIndex, setHourIndex] = useState(() => hourStore?.getHour() ?? 0)

  useEffect(() => {
    if (!hourStore) return undefined
    setHourIndex(hourStore.getHour())
    return hourStore.subscribe(setHourIndex)
  }, [hourStore])

  useEffect(() => {
    if (!map || typeof L.heatLayer !== 'function') return

    const layer = guardHeatLayerRedraw(
      L.heatLayer([], {
        radius: zoomToHeatRadius(map.getZoom()),
        blur: 18,
        maxZoom: 4,
        max: 1.8,
        minOpacity: 0.02,
        gradient: HEAT_GRADIENT,
      })
    )

    layerRef.current = layer

    const handleZoomEnd = () => {
      if (!map.hasLayer(layer)) return
      layer.setOptions({ radius: zoomToHeatRadius(map.getZoom()) })
      layer.redraw()
    }

    map.on('zoomend', handleZoomEnd)

    return () => {
      map.off('zoomend', handleZoomEnd)
      cancelPendingHeatFrame(layer)
      if (map.hasLayer(layer)) {
        map.removeLayer(layer)
      }
      layerRef.current = null
    }
  }, [map])

  useEffect(() => {
    const layer = layerRef.current
    if (!map || !layer) return

    if (!visible || !Array.isArray(points) || points.length === 0) {
      cancelPendingHeatFrame(layer)
      if (map.hasLayer(layer)) {
        map.removeLayer(layer)
      }
      return
    }

    if (!map.hasLayer(layer)) {
      layer.addTo(map)
    }

    const latLngs = reduceToMaxPerCell(toHeatLatLngs(points, hourIndex), 0.25)
    if (map.hasLayer(layer)) {
      layer.setLatLngs(latLngs)
      layer.redraw()
    }
  }, [map, points, hourIndex, visible])

  return null
}
