import { useQuery } from '@tanstack/react-query'
import { inspectVideo } from '@/api/videos'
import { isYouTubeUrl } from '@/lib/youtube'
import { inspectKey } from './keys'

/** Probes the URL as soon as it looks like a YouTube link. Never touches the GPU. */
export function useInspectVideo(url: string) {
  const trimmed = url.trim()
  return useQuery({
    queryKey: inspectKey(trimmed),
    queryFn: () => inspectVideo(trimmed),
    enabled: isYouTubeUrl(trimmed),
    staleTime: 5 * 60 * 1000,
    retry: false,
  })
}
