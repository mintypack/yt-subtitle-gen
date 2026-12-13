/** Pure review player logic. No React, so these stay unit-testable. */
import type { Cue, Job, Track } from '@/api/types'

/** How far the video may drift from the audio, in seconds, before it is reseeked. */
const MAX_DRIFT_S = 0.3

/** The index of the cue playing at ms, or null in a gap. Cues are sorted by start. */
export function activeCue(cues: Cue[], ms: number): number | null {
  let lo = 0
  let hi = cues.length - 1
  let found = -1
  // Find the last cue that starts at or before ms.
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (cues[mid].start_ms <= ms) {
      found = mid
      lo = mid + 1
    } else {
      hi = mid - 1
    }
  }
  if (found < 0 || ms >= cues[found].end_ms) return null
  return cues[found].index
}

/** Where to move the video so it matches the audio, or null when it is close enough. */
export function videoSeekTarget(audioS: number, videoS: number): number | null {
  return Math.abs(audioS - videoS) > MAX_DRIFT_S ? audioS : null
}

/** The tracks shown first: the generated ones, at most two. */
export function defaultTracks(tracks: Track[]): string[] {
  const generated = tracks.filter((track) => track.kind === 'generated')
  return (generated.length > 0 ? generated : tracks).slice(0, 2).map((track) => track.id)
}

export type AudioSourceId = 'original' | 'cleaned'

export function audioSources(job: Pick<Job, 'media'>): { id: AudioSourceId; label: string }[] {
  if (!job.media.audio) return []
  const sources: { id: AudioSourceId; label: string }[] = [{ id: 'original', label: 'Original' }]
  if (job.media.cleaned === 'ready') sources.push({ id: 'cleaned', label: 'Cleaned (Inworld)' })
  return sources
}

/** What the player says about missing media, or null when there is nothing to say. */
export function mediaNotice(job: Pick<Job, 'media'>, downloadVideo: boolean): string | null {
  const { media } = job
  if (!media.audio) return 'No media for this job yet. Fetch it to play along with the subtitles.'
  if (media.cleaned === 'missing') {
    return 'The cleaned audio is no longer kept. Regenerate with Isolate vocals on to make it again.'
  }
  if (!media.video && downloadVideo) return 'Audio only. Fetch media to add the video.'
  return null
}

/** Whether Fetch media would bring back something missing: the audio, or a wanted video. */
export function canFetchMedia(job: Pick<Job, 'media'>, downloadVideo: boolean): boolean {
  return !job.media.audio || (!job.media.video && downloadVideo)
}

/** A media element's clock in whole milliseconds, so 1.005 s reads as 1005, not 1004.999. */
export function clockMs(seconds: number): number {
  return Math.round(seconds * 1000)
}

export interface Resume {
  time: number
  play: boolean
}

/**
 * Where to pick up after a source change.
 *
 * A restore still waiting for the previous source wins: that source never
 * loaded, so the element already reads 0 and paused.
 */
export function resumePoint(
  pending: Resume | null,
  element: { currentSrc: string; currentTime: number; paused: boolean },
): Resume | null {
  if (pending) return pending
  if (!element.currentSrc) return null
  return { time: element.currentTime, play: !element.paused }
}
