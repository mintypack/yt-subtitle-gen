import { describe, expect, it } from 'vitest'
import type { Cue, MediaState } from '@/api/types'
import {
  activeCue,
  audioSources,
  canFetchMedia,
  clockMs,
  mediaNotice,
  resumePoint,
  videoSeekTarget,
} from './player'

const cue = (index: number, start_ms: number, end_ms: number): Cue => ({
  index,
  start_ms,
  end_ms,
  text: {},
})
const cues = [cue(1, 1000, 2000), cue(2, 2500, 4000), cue(3, 4000, 5000)]
const withMedia = (media: MediaState) => ({ media })

describe('activeCue', () => {
  it('finds the cue under the playhead', () => {
    expect(activeCue(cues, 1000)).toBe(1)
    expect(activeCue(cues, 1500)).toBe(1)
    expect(activeCue(cues, 4000)).toBe(3)
  })

  it('returns null in a gap, before the first cue and after the last', () => {
    expect(activeCue(cues, 2200)).toBeNull()
    expect(activeCue(cues, 0)).toBeNull()
    expect(activeCue(cues, 5000)).toBeNull()
    expect(activeCue([], 0)).toBeNull()
  })
})

describe('videoSeekTarget', () => {
  it('leaves the video alone within the drift limit', () => {
    expect(videoSeekTarget(10, 9.8)).toBeNull()
    expect(videoSeekTarget(10, 10.25)).toBeNull()
  })

  it('seeks the video to the audio past the limit', () => {
    expect(videoSeekTarget(10, 9.6)).toBe(10)
    expect(videoSeekTarget(10, 11)).toBe(10)
  })
})

describe('audioSources', () => {
  it('offers cleaned audio only when it is kept', () => {
    const ids = (media: MediaState) => audioSources(withMedia(media)).map((s) => s.id)
    expect(ids({ audio: true, video: false, cleaned: 'none' })).toEqual(['original'])
    expect(ids({ audio: true, video: false, cleaned: 'missing' })).toEqual(['original'])
    expect(ids({ audio: true, video: false, cleaned: 'ready' })).toEqual(['original', 'cleaned'])
    expect(ids({ audio: false, video: false, cleaned: 'none' })).toEqual([])
  })

  it('labels the cleaned audio with its model', () => {
    const sources = audioSources(withMedia({ audio: true, video: false, cleaned: 'ready' }))
    expect(sources.map((s) => s.label)).toEqual(['Original', 'Cleaned (Inworld)'])
  })
})

describe('mediaNotice', () => {
  it('asks to fetch when there is no audio', () => {
    expect(mediaNotice(withMedia({ audio: false, video: false, cleaned: 'none' }), false)).toBe(
      'No media for this job yet. Fetch it to play along with the subtitles.',
    )
  })

  it('explains a cleaned file that is gone', () => {
    expect(mediaNotice(withMedia({ audio: true, video: true, cleaned: 'missing' }), true)).toBe(
      'The cleaned audio is no longer kept. Regenerate with Isolate vocals on to make it again.',
    )
  })

  it('offers the video only when the setting wants one', () => {
    const audioOnly = withMedia({ audio: true, video: false, cleaned: 'none' })
    expect(mediaNotice(audioOnly, true)).toBe('Audio only. Fetch media to add the video.')
    expect(mediaNotice(audioOnly, false)).toBeNull()
  })

  it('says nothing when everything is there', () => {
    expect(mediaNotice(withMedia({ audio: true, video: true, cleaned: 'ready' }), true)).toBeNull()
  })
})

describe('clockMs', () => {
  it('rounds the media clock so a seek to a cue start lands on that cue', () => {
    expect(1.005 * 1000).not.toBe(1005)
    expect(clockMs(1.005)).toBe(1005)
    expect(activeCue([cue(1, 0, 1005), cue(2, 1005, 2000)], clockMs(1.005))).toBe(2)
  })
})

describe('resumePoint', () => {
  const loading = { currentSrc: 'a', currentTime: 0, paused: true }
  it('keeps a restore that has not happened yet', () => {
    expect(resumePoint({ time: 60, play: true }, loading)).toEqual({ time: 60, play: true })
  })
  it('reads the element when nothing is pending', () => {
    expect(resumePoint(null, { currentSrc: 'a', currentTime: 12, paused: false })).toEqual({
      time: 12,
      play: true,
    })
  })
  it('has nothing to restore before the first source', () => {
    expect(resumePoint(null, { currentSrc: '', currentTime: 0, paused: true })).toBeNull()
  })
})

describe('canFetchMedia', () => {
  it('offers a fetch when the audio is missing, even for an isolated job', () => {
    expect(canFetchMedia(withMedia({ audio: false, video: false, cleaned: 'missing' }), false)).toBe(true)
  })
  it('offers the video when it is wanted, even with the cleaned file gone', () => {
    expect(canFetchMedia(withMedia({ audio: true, video: false, cleaned: 'missing' }), true)).toBe(true)
  })
  it('offers nothing a fetch cannot bring back', () => {
    expect(canFetchMedia(withMedia({ audio: true, video: false, cleaned: 'missing' }), false)).toBe(false)
    expect(canFetchMedia(withMedia({ audio: true, video: true, cleaned: 'none' }), true)).toBe(false)
  })
})
