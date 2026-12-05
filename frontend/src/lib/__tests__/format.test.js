import { describe, expect, it } from 'vitest'
import {
  formatDuration,
  formatLocalDateTime,
  formatMiles,
  formatRouteSummary,
  getTomorrow8amLocalValue,
  localInputToTzIso,
} from '../format'

describe('format helpers', () => {
  it('formats miles cleanly', () => {
    expect(formatMiles(1003.14)).toBe('1,003.1 mi')
    expect(formatMiles(0)).toBe('0 mi')
    expect(formatMiles(null)).toBe('—')
  })

  it('formats duration into hours and minutes', () => {
    expect(formatDuration(907)).toBe('15h 07m')
    expect(formatDuration(45)).toBe('45m')
    expect(formatDuration(undefined)).toBe('—')
  })

  it('formats UTC ISO timestamp into readable local date/time with timezone name', () => {
    const out = formatLocalDateTime('2026-12-05T14:00:00+00:00', 'UTC')
    expect(out).toContain('Dec 5')
    expect(out).toContain('UTC')
  })

  it('computes tomorrow 8:00 AM in YYYY-MM-DDTHH:MM format', () => {
    const base = new Date(2026, 11, 5, 16, 30, 0) // Dec 5, 2026
    expect(getTomorrow8amLocalValue(base)).toBe('2026-12-06T08:00')
  })

  it('converts local datetime input to timezone-aware ISO including DST offsets', () => {
    // Standard time (-06:00, e.g. US Central Winter)
    expect(localInputToTzIso('2026-12-05T08:00', -360)).toBe('2026-12-05T08:00:00-06:00')
    // DST summer (-05:00, e.g. US Central Summer)
    expect(localInputToTzIso('2026-07-15T08:00', -300)).toBe('2026-07-15T08:00:00-05:00')
    // Positive offset (+05:00, e.g. PKT)
    expect(localInputToTzIso('2026-12-05T08:00', 300)).toBe('2026-12-05T08:00:00+05:00')
  })

  it('collapses consecutive duplicate road names in route summaries', () => {
    expect(formatRouteSummary('US 36 / US 36')).toBe('US 36')
    expect(formatRouteSummary('I 55 South, US 36 / US 36, I 70')).toBe(
      'I 55 South, US 36, I 70'
    )
    expect(formatRouteSummary('I-80 W / us 36 / US 36 / I-70 E')).toBe('I-80 W, us 36, I-70 E')
    expect(formatRouteSummary('I-80 / US 36 / I-80')).toBe('I-80, US 36, I-80')
    expect(formatRouteSummary('')).toBe('')
    expect(formatRouteSummary(null)).toBe('')
  })
})
