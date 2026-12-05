import { describe, expect, it } from 'vitest'
import { RISK_LEVELS, getRiskMeta } from '../riskColors'

describe('riskColors', () => {
  it('defines all 6 risk levels with labels and hex colors', () => {
    expect(RISK_LEVELS.low.hex).toBe('#22c55e')
    expect(RISK_LEVELS.moderate.hex).toBe('#eab308')
    expect(RISK_LEVELS.high.hex).toBe('#f97316')
    expect(RISK_LEVELS.severe.hex).toBe('#ef4444')
    expect(RISK_LEVELS.no_travel.hex).toBe('#7f1d1d')
    expect(RISK_LEVELS.unknown.hex).toBe('#64748b')

    expect(RISK_LEVELS.severe.icon).toBe('alert-triangle')
    expect(RISK_LEVELS.no_travel.icon).toBe('ban')
  })

  it('maps null or unknown level to unknown metadata', () => {
    expect(getRiskMeta(null).key).toBe('unknown')
    expect(getRiskMeta(undefined).key).toBe('unknown')
    expect(getRiskMeta('weird').key).toBe('unknown')
    expect(getRiskMeta('high').label).toBe('High')
  })
})
