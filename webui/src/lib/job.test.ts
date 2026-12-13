import { describe, expect, it } from 'vitest'
import type { Cue, JobStatus } from '@/api/types'
import { canceledWithoutResult, hasResult, rerunNotice } from './job'

const cue = (index: number): Cue => ({ index, start_ms: 0, end_ms: 1000, text: { a: 'x' } })
const job = (status: JobStatus, count: number) => ({
  status,
  cues: Array.from({ length: count }, (_, i) => cue(i)),
})

describe('hasResult', () => {
  it('is true for a finished, canceled or failed job that has cues', () => {
    expect(hasResult(job('done', 3))).toBe(true)
    expect(hasResult(job('canceled', 3))).toBe(true)
    expect(hasResult(job('failed', 3))).toBe(true)
  })

  it('is false while the job runs, or when there are no cues', () => {
    expect(hasResult(job('running', 3))).toBe(false)
    expect(hasResult(job('queued', 3))).toBe(false)
    expect(hasResult(job('canceled', 0))).toBe(false)
  })
})

describe('rerunNotice', () => {
  it('explains which result is shown after a canceled or failed re-run', () => {
    expect(rerunNotice(job('canceled', 3))).toBe('Regeneration canceled. Showing the previous result.')
    expect(rerunNotice(job('failed', 3))).toBe('Regeneration failed. Showing the previous result.')
  })

  it('is null when there is nothing to explain', () => {
    expect(rerunNotice(job('done', 3))).toBeNull()
    expect(rerunNotice(job('canceled', 0))).toBeNull()
  })
})

describe('canceledWithoutResult', () => {
  it('is true only for a canceled job with no cues to fall back on', () => {
    expect(canceledWithoutResult(job('canceled', 0))).toBe(true)
    expect(canceledWithoutResult(job('canceled', 3))).toBe(false)
    expect(canceledWithoutResult(job('failed', 0))).toBe(false)
  })
})
