/** Client-side URL sanity check. The backend is still the authority. */

const HOSTS = new Set([
  'youtube.com',
  'www.youtube.com',
  'm.youtube.com',
  'music.youtube.com',
  'youtu.be',
])

export function isYouTubeUrl(value: string): boolean {
  const trimmed = value.trim()
  if (!trimmed) return false
  try {
    const parsed = new URL(trimmed)
    if (!HOSTS.has(parsed.hostname)) return false
    if (parsed.hostname === 'youtu.be') return parsed.pathname.length > 1
    if (parsed.pathname === '/watch') return Boolean(parsed.searchParams.get('v'))
    return /^\/(shorts|live|embed)\/.+/.test(parsed.pathname)
  } catch {
    return false
  }
}

/** The YouTube watch page for a video id. */
export function watchUrl(videoId: string): string {
  return `https://www.youtube.com/watch?v=${videoId}`
}
