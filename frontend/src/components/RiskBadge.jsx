import { AlertTriangle, Ban, HelpCircle } from 'lucide-react'
import { getRiskMeta } from '../lib/riskColors'

export default function RiskBadge({ level, className = '' }) {
  const meta = getRiskMeta(level)

  const renderIcon = () => {
    if (meta.icon === 'alert-triangle') return <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
    if (meta.icon === 'ban') return <Ban className="w-3.5 h-3.5 shrink-0" />
    if (meta.icon === 'help-circle') return <HelpCircle className="w-3.5 h-3.5 shrink-0" />
    return <span className={`w-2 h-2 rounded-full shrink-0 ${meta.dotClass}`} />
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium border ${meta.bgClass} ${meta.textClass} ${meta.borderClass} ${className}`}
    >
      {renderIcon()}
      <span>{meta.label}</span>
    </span>
  )
}
