import { AlertOctagon, RotateCcw } from 'lucide-react'

export default function ErrorBanner({ error, onRetry }) {
  if (!error || error.code === 'validation_error') return null

  const title =
    error.code === 'network_error'
      ? 'Connection Error'
      : error.code === 'timeout_error'
      ? 'Request Timed Out'
      : 'Service Error'

  return (
    <div
      role="alert"
      className="p-3.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-900 space-y-2"
    >
      <div className="flex items-start gap-2">
        <AlertOctagon className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold">{title}</p>
          <p className="mt-0.5 text-red-800">{error.message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-red-300 text-red-800 font-medium hover:bg-red-100 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          Retry
        </button>
      )}
    </div>
  )
}
