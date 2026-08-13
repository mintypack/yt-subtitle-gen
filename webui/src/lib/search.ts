/**
 * Case-insensitive substring search over cue text, returning segments rather than
 * HTML so the result renders as React nodes instead of dangerouslySetInnerHTML.
 */

import type { Cue } from '@/api/types'

export interface Segment {
  text: string
  match: boolean
}

export function splitHighlight(text: string, query: string): Segment[] {
  if (!query) return [{ text, match: false }]
  const needle = query.toLowerCase()
  const haystack = text.toLowerCase()

  const segments: Segment[] = []
  let cursor = 0
  let found = haystack.indexOf(needle, cursor)
  while (found !== -1) {
    if (found > cursor) segments.push({ text: text.slice(cursor, found), match: false })
    segments.push({ text: text.slice(found, found + query.length), match: true })
    cursor = found + query.length
    found = haystack.indexOf(needle, cursor)
  }
  if (cursor < text.length) segments.push({ text: text.slice(cursor), match: false })
  return segments
}

/** A cue matches when any of its tracks contains the query. */
export function cueMatches(cue: Cue, query: string): boolean {
  if (!query) return true
  const needle = query.toLowerCase()
  return Object.values(cue.text).some((text) => text.toLowerCase().includes(needle))
}

export function filterCues(cues: Cue[], query: string): Cue[] {
  if (!query) return cues
  return cues.filter((cue) => cueMatches(cue, query))
}
