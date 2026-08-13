import { describe, expect, it } from 'vitest'
import { diffMask, diffTokens } from './diff'

describe('diffMask', () => {
  it('marks every word as shared when the lines match', () => {
    expect(diffMask(['we', 'are', 'here'], ['we', 'are', 'here'])).toEqual([true, true, true])
  })

  it('ignores case and punctuation', () => {
    expect(diffMask(['Hey,', 'there!'], ['hey', 'there'])).toEqual([true, true])
  })

  it('marks only the words missing from the other line', () => {
    expect(diffMask(['the', 'quick', 'fox'], ['the', 'slow', 'fox'])).toEqual([true, false, true])
  })

  it('marks everything when the other line is empty', () => {
    expect(diffMask(['one', 'two'], [])).toEqual([false, false])
  })

  it('keeps the longest common subsequence rather than a positional compare', () => {
    // "a b c" vs "b c" — the leading "a" is the only insertion.
    expect(diffMask(['a', 'b', 'c'], ['b', 'c'])).toEqual([false, true, true])
  })
})

describe('diffTokens', () => {
  it('returns unchanged tokens when there is nothing to compare against', () => {
    expect(diffTokens('hello world', undefined)).toEqual([
      { text: 'hello', changed: false },
      { text: 'world', changed: false },
    ])
  })

  it('flags the differing word', () => {
    expect(diffTokens('that waiting is', 'that weighting is')).toEqual([
      { text: 'that', changed: false },
      { text: 'waiting', changed: true },
      { text: 'is', changed: false },
    ])
  })

  it('drops the empty tokens that collapsed whitespace would produce', () => {
    expect(diffTokens('  spaced   out  ', 'spaced out')).toHaveLength(2)
  })
})
