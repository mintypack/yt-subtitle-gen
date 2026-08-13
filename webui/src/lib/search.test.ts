import { describe, expect, it } from 'vitest'
import type { Cue } from '@/api/types'
import { cueMatches, filterCues, splitHighlight } from './search'

const cue = (index: number, text: Record<string, string>): Cue => ({
  index,
  start_ms: index * 1000,
  end_ms: index * 1000 + 900,
  text,
})

describe('splitHighlight', () => {
  it('returns the whole string unmatched when there is no query', () => {
    expect(splitHighlight('hello', '')).toEqual([{ text: 'hello', match: false }])
  })

  it('splits around every occurrence, preserving the original casing', () => {
    expect(splitHighlight('Cat and cat', 'cat')).toEqual([
      { text: 'Cat', match: true },
      { text: ' and ', match: false },
      { text: 'cat', match: true },
    ])
  })

  it('handles a match at the very end', () => {
    expect(splitHighlight('a cat', 'cat')).toEqual([
      { text: 'a ', match: false },
      { text: 'cat', match: true },
    ])
  })

  it('treats regex characters as literals', () => {
    expect(splitHighlight('cost is $5 (net)', '$5')).toEqual([
      { text: 'cost is ', match: false },
      { text: '$5', match: true },
      { text: ' (net)', match: false },
    ])
  })
})

describe('cueMatches', () => {
  it('matches when any track contains the query', () => {
    expect(cueMatches(cue(1, { 'wh-en': 'hello', 'llm-es': 'hola' }), 'hola')).toBe(true)
  })

  it('does not match when no track contains the query', () => {
    expect(cueMatches(cue(1, { 'wh-en': 'hello' }), 'bonjour')).toBe(false)
  })

  it('matches everything when the query is empty', () => {
    expect(cueMatches(cue(1, {}), '')).toBe(true)
  })
})

describe('filterCues', () => {
  it('keeps only the matching cues', () => {
    const cues = [cue(1, { a: 'apple' }), cue(2, { a: 'banana' })]
    expect(filterCues(cues, 'ban').map((c) => c.index)).toEqual([2])
  })

  it('returns the original list when the query is empty', () => {
    const cues = [cue(1, { a: 'apple' })]
    expect(filterCues(cues, '')).toBe(cues)
  })
})
