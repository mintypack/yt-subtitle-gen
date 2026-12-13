import type { CaptionTrack } from '@/api/types'

/**
 * The published caption to start from when the transcript comes from YouTube:
 * the one in the audio language if there is one, else the first uploaded track.
 */
export function defaultCaptionLang(tracks: CaptionTrack[], audioLang: string): string | null {
  const match =
    tracks.find((track) => track.lang === audioLang) ??
    tracks.find((track) => track.lang.startsWith(audioLang)) ??
    tracks.find((track) => track.kind === 'manual') ??
    tracks[0]
  return match?.lang ?? null
}
