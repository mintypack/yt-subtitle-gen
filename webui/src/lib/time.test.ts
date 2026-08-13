import { describe, expect, it } from 'vitest'
import { formatCueRange, formatDuration } from './time'

describe('formatDuration', () => {
  it('formats under an hour as m:ss', () => {
    expect(formatDuration(213_000)).toBe('3:33')
  })

  it('formats an hour or more as h:mm:ss', () => {
    expect(formatDuration(3_852_000)).toBe('1:04:12')
  })

  it('returns an empty string for a missing duration', () => {
    expect(formatDuration(null)).toBe('')
    expect(formatDuration(undefined)).toBe('')
  })

  it('formats zero rather than treating it as missing', () => {
    expect(formatDuration(0)).toBe('0:00')
  })
})

describe('formatCueRange', () => {
  it('pads both ends to mm:ss', () => {
    expect(formatCueRange(1_000, 4_000)).toBe('00:01 - 00:04')
  })

  it('truncates rather than rounds, so a cue never reads past its end', () => {
    expect(formatCueRange(1_900, 4_900)).toBe('00:01 - 00:04')
  })
})
