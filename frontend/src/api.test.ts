import { describe, it, expect } from 'vitest'
import { inr, num, pct, statusColor } from './api'
describe('formatting helpers', () => {
  it('formats INR with en-IN grouping', () => { expect(inr(100000)).toContain('1,00,000') })
  it('handles nulls', () => { expect(inr(null)).toBe('—'); expect(num(undefined)).toBe('—'); expect(pct(null)).toBe('—') })
  it('status colours distinguish WAIT from BUY', () => { expect(statusColor('WAIT_FOR_ENTRY')).not.toBe(statusColor('BUY_CANDIDATE')) })
})
