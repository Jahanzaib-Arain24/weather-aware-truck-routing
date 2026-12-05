import { useEffect, useState } from 'react'
import { Map, Truck } from 'lucide-react'
import SearchForm from './components/SearchForm'
import RouteList from './components/RouteList'
import Skeletons from './components/Skeletons'
import ErrorBanner from './components/ErrorBanner'
import { useAnalyze } from './hooks/useAnalyze'

export default function App() {
  const { data, loading, loadingStep, slowNotice, error, analyze, retry } = useAnalyze()
  const [selectedRouteId, setSelectedRouteId] = useState(null)

  useEffect(() => {
    if (data?.recommended_route_id) {
      setSelectedRouteId(data.recommended_route_id)
    }
  }, [data])

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-slate-50 text-slate-900">
      <aside className="w-full lg:w-[380px] lg:h-screen lg:overflow-y-auto shrink-0 bg-white border-b lg:border-b-0 lg:border-r border-slate-200 p-5 space-y-6">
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

        <SearchForm onSubmit={analyze} loading={loading} serverError={error} />

        <section aria-label="Route results" className="space-y-3">
          {loading && <Skeletons step={loadingStep} slowNotice={slowNotice} />}

          {!loading && error && <ErrorBanner error={error} onRetry={retry} />}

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

      <main className="flex-1 min-h-[320px] lg:h-screen p-4 lg:p-6 flex items-center justify-center bg-slate-100">
        <div className="w-full h-full min-h-[280px] rounded-2xl border border-dashed border-slate-300 bg-white/80 flex flex-col items-center justify-center p-6 text-center">
          <Map className="w-10 h-10 text-slate-400 mb-3" />
          <p className="text-sm font-semibold text-slate-700">Map coming in the next step</p>
          <p className="mt-1 text-xs text-slate-500 max-w-xs">
            Interactive routes, risk checkpoints, and 48-hour weather heatmap will render here in
            Phase 7 &amp; 8.
          </p>
        </div>
      </main>
    </div>
  )
}
