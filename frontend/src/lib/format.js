export function formatMiles(miles) {
  if (miles === null || miles === undefined || Number.isNaN(Number(miles))) return '—'
  const num = Number(miles)
  return `${num.toLocaleString('en-US', { maximumFractionDigits: 1 })} mi`
}

export function formatDuration(durationMin) {
  if (durationMin === null || durationMin === undefined || Number.isNaN(Number(durationMin))) {
    return '—'
  }
  const total = Math.max(0, Math.round(Number(durationMin)))
  const hours = Math.floor(total / 60)
  const mins = total % 60
  if (hours === 0) return `${mins}m`
  return `${hours}h ${String(mins).padStart(2, '0')}m`
}

export function getDeviceTimezoneName() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Local'
  } catch {
    return 'Local'
  }
}

export function formatLocalDateTime(isoString, timeZone = undefined) {
  if (!isoString) return '—'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return '—'
  const opts = {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  }
  if (timeZone) opts.timeZone = timeZone
  return new Intl.DateTimeFormat('en-US', opts).format(date)
}

export function getTomorrow8amLocalValue(now = new Date()) {
  const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 8, 0, 0)
  const pad = (n) => String(n).padStart(2, '0')
  return (
    `${tomorrow.getFullYear()}-${pad(tomorrow.getMonth() + 1)}-${pad(tomorrow.getDate())}` +
    `T${pad(tomorrow.getHours())}:${pad(tomorrow.getMinutes())}`
  )
}

/**
 * Convert a `datetime-local` string ("YYYY-MM-DDTHH:MM") into a timezone-aware
 * ISO-8601 string using the browser's offset on that specific date (DST-safe).
 */
export function localInputToTzIso(localValue, offsetMinutesOverride = null) {
  if (!localValue || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(localValue)) {
    throw new Error('Invalid local datetime value')
  }
  const [datePart, timePart] = localValue.split('T')
  const [year, month, day] = datePart.split('-').map(Number)
  const [hour, minute] = timePart.split(':').map(Number)

  // JS Date(y, m-1, d, h, min) uses local timezone rules for that exact date (including DST).
  const localDate = new Date(year, month - 1, day, hour, minute, 0)
  const offsetEastMin =
    offsetMinutesOverride !== null ? offsetMinutesOverride : -localDate.getTimezoneOffset()

  const sign = offsetEastMin >= 0 ? '+' : '-'
  const absMin = Math.abs(offsetEastMin)
  const offH = String(Math.floor(absMin / 60)).padStart(2, '0')
  const offM = String(absMin % 60).padStart(2, '0')
  const pad = (n) => String(n).padStart(2, '0')

  return `${year}-${pad(month)}-${pad(day)}T${pad(hour)}:${pad(minute)}:00${sign}${offH}:${offM}`
}

/**
 * Collapse consecutive duplicate road names (case-insensitive) across "/" and ","
 * separators in a route summary (e.g. "I 55 South, US 36 / US 36, I 70" -> "I 55 South, US 36, I 70").
 */
export function formatRouteSummary(summary) {
  if (!summary || typeof summary !== 'string') return ''
  const tokens = summary
    .split(/\s*(?:\/|,)\s*/)
    .map((t) => t.trim())
    .filter(Boolean)
  const deduped = []
  for (const token of tokens) {
    if (
      deduped.length === 0 ||
      deduped[deduped.length - 1].toLowerCase() !== token.toLowerCase()
    ) {
      deduped.push(token)
    }
  }
  return deduped.join(', ')
}
