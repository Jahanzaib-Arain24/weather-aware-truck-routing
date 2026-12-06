import { useCallback, useEffect, useState } from 'react'
import { Truck } from 'lucide-react'
import { pingHealth } from './api/client'
import SearchForm from './components/SearchForm'
import RouteList from './components/RouteList'
import Skeletons from './components/Skeletons'
import ErrorBanner from './components/ErrorBanner'
import MapView from './components/MapView'
import { useAnalyze } from './hooks/useAnalyze'
import { useHeatmap } from './hooks/useHeatmap'
import { startWarmup, WARMUP_MESSAGE } from './lib/warmup'

let warmupStarted = false

export default function App() {
  const { data, loadLb, departureTime, loading, loadingStep, slowNotice, error, analyze, retry } =
    useAnalyze()
  const heatmap = useHeatmap()
  const { loadHeatmap, clearHeatmap } = heatmap
  const [selectedRouteId, setSelectedRouteId] = useState(null)
  const [warmingUp, setWarmingUp] = useState(false)

  useEffect(() => {
    if (warmupStarted) return
    warmupStarted = true
    startWarmup({ ping: pingHealth, onSlowChange: setWarmingUp })
  }, [])

  const handleAnalyze = useCallback(
    (payload) => {
      clearHeatmap()
      return analyze(payload)
    },
    [analyze, clearHeatmap]
  )

  const handleRetry = useCallback(() => {
    clearHeatmap()
    return retry()
  }, [clearHeatmap, retry])

  useEffect(() => {
    if (data?.recommended_route_id) {
      setSelectedRouteId(data.recommended_route_id)
    }
  }, [data])

  useEffect(() => {
    if (data?.routes?.length && loadLb !== null) {
      loadHeatmap(data.routes, loadLb)
    }
  }, [data, loadLb, loadHeatmap])

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-slate-50 text-slate-900">
      <aside className="order-2 lg:order-1 w-full lg:w-[380px] lg:h-screen lg:overflow-y-auto shrink-0 bg-white border-t lg:border-t-0 lg:border-r border-slate-200 p-5 pb-16 space-y-6">
        <header className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-lg bg-blue-600 text-white flex items-center justify-center shrink-0">
            <Truck className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight text-slate-900">
              Weather-Aware Routing
            </h1>
            <p className="text-xs text-slate-500">Safest US truck route by ETA weather</p>
          </div>
        </header>

        {warmingUp && (
          <div
            role="status"
            className="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-800 text-xs leading-snug"
          >
            {WARMUP_MESSAGE}
          </div>
        )}

        <SearchForm onSubmit={handleAnalyze} loading={loading} serverError={error} />

        <section aria-label="Route results" className="space-y-3">
          {loading && <Skeletons step={loadingStep} slowNotice={slowNotice} />}

          {!loading && error && <ErrorBanner error={error} onRetry={handleRetry} />}

          {!loading && !error && data && (
            <RouteList
              data={data}
              selectedRouteId={selectedRouteId}
              onSelectRoute={setSelectedRouteId}
            />
          )}

          {!loading && !error && !data && (
            <div className="p-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/70 text-center">
              <p className="text-xs text-slate-500">
                Enter a US origin, destination, departure time, and load weight to compare up to 3
                routes.
              </p>
            </div>
          )}
        </section>
      </aside>

      <main className="order-1 lg:order-2 h-[45vh] min-h-[260px] lg:h-screen lg:flex-1 bg-slate-100">
        <MapView
          data={data}
          selectedRouteId={selectedRouteId}
          onSelectRoute={setSelectedRouteId}
          heatmap={heatmap}
          departureTime={departureTime}
        />
      </main>
    </div>
  )
}
