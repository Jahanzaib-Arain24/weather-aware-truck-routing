import { Loader2 } from 'lucide-react'

export default function Skeletons({ step, slowNotice }) {
  return (
    <div className="space-y-3" aria-live="polite">
      <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 text-xs text-blue-900">
        <div className="flex items-center gap-2 font-medium">
          <Loader2 className="w-4 h-4 animate-spin text-blue-600 shrink-0" />
          <span>{step || 'Analyzing routes…'}</span>
        </div>
        <p className="mt-1 text-[11px] text-blue-700">
          First-time analysis may take 10–20 seconds while fetching live routes &amp; weather.
        </p>
        {slowNotice && (
          <p className="mt-1 text-[11px] font-medium text-blue-800">
            Still working — checking weather across all route checkpoints…
          </p>
        )}
      </div>

      {[1, 2, 3].map((n) => (
        <div
          key={n}
          className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-2.5 animate-pulse"
        >
          <div className="flex justify-between">
            <div className="h-4 w-40 bg-slate-200 rounded" />
            <div className="h-5 w-16 bg-slate-200 rounded-full" />
          </div>
          <div className="h-3 w-28 bg-slate-200 rounded" />
          <div className="pt-2 border-t border-slate-100 grid grid-cols-3 gap-2">
            <div className="h-6 bg-slate-100 rounded" />
            <div className="h-6 bg-slate-100 rounded" />
            <div className="h-6 bg-slate-100 rounded" />
          </div>
        </div>
      ))}
    </div>
  )
}
