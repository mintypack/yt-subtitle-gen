import { api } from './client'
import type { VideoMetadata } from './types'

export function inspectVideo(url: string) {
  return api.post<VideoMetadata>('/videos/inspect', { url })
}
