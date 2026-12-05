export const RISK_LEVELS = {
  low: {
    key: 'low',
    label: 'Low',
    hex: '#22c55e',
    bgClass: 'bg-emerald-50',
    textClass: 'text-emerald-800',
    borderClass: 'border-emerald-200',
    dotClass: 'bg-[#22c55e]',
    icon: null,
  },
  moderate: {
    key: 'moderate',
    label: 'Moderate',
    hex: '#eab308',
    bgClass: 'bg-yellow-50',
    textClass: 'text-yellow-800',
    borderClass: 'border-yellow-200',
    dotClass: 'bg-[#eab308]',
    icon: null,
  },
  high: {
    key: 'high',
    label: 'High',
    hex: '#f97316',
    bgClass: 'bg-orange-50',
    textClass: 'text-orange-800',
    borderClass: 'border-orange-200',
    dotClass: 'bg-[#f97316]',
    icon: null,
  },
  severe: {
    key: 'severe',
    label: 'Severe',
    hex: '#ef4444',
    bgClass: 'bg-red-50',
    textClass: 'text-red-800',
    borderClass: 'border-red-200',
    dotClass: 'bg-[#ef4444]',
    icon: 'alert-triangle',
  },
  no_travel: {
    key: 'no_travel',
    label: 'No Travel',
    hex: '#7f1d1d',
    bgClass: 'bg-red-950/10',
    textClass: 'text-red-950',
    borderClass: 'border-red-900/30',
    dotClass: 'bg-[#7f1d1d]',
    icon: 'ban',
  },
  unknown: {
    key: 'unknown',
    label: 'Unknown',
    hex: '#64748b',
    bgClass: 'bg-slate-100',
    textClass: 'text-slate-700',
    borderClass: 'border-slate-300',
    dotClass: 'bg-[#64748b]',
    icon: 'help-circle',
  },
}

export function getRiskMeta(level) {
  if (!level) return RISK_LEVELS.unknown
  return RISK_LEVELS[level] || RISK_LEVELS.unknown
}
