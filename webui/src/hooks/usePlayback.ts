import { useEffect, useRef, useState } from 'react'
import { type Resume, clockMs, resumePoint, videoSeekTarget } from '@/lib/player'

/** HTMLMediaElement.HAVE_FUTURE_DATA: enough is buffered to play on from here. */
const HAVE_FUTURE_DATA = 3

/**
 * Playback with the audio element as the one clock.
 *
 * The video is muted and follows the audio: it plays, pauses and seeks with it,
 * and is nudged back when it drifts. Changing src keeps the position and
 * whether it was playing.
 */
export function usePlayback(src: string | null) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState(false)
  const [currentMs, setCurrentMs] = useState(0)
  const [durationMs, setDurationMs] = useState(0)
  // A source change whose new file has not loaded yet.
  const pending = useRef<Resume | null>(null)

  // Swap the source by hand, so the old position can be read before it resets.
  useEffect(() => {
    const audio = audioRef.current
    if (!audio) return
    if (!src) {
      audio.removeAttribute('src')
      audio.load()
      return
    }
    const resume = resumePoint(pending.current, audio)
    pending.current = resume
    audio.src = src
    const restore = () => {
      pending.current = null
      if (!resume) return
      audio.currentTime = resume.time
      if (resume.play) void audio.play().catch(() => undefined)
    }
    audio.addEventListener('loadedmetadata', restore, { once: true })
    return () => audio.removeEventListener('loadedmetadata', restore)
  }, [src])

  // Mirror the audio's state onto React and onto the video.
  useEffect(() => {
    const audio = audioRef.current
    if (!audio) return
    const video = () => videoRef.current
    const onPlay = () => {
      setPlaying(true)
      void video()?.play().catch(() => undefined)
    }
    const onPause = () => {
      setPlaying(false)
      video()?.pause()
    }
    // A buffering audio track holds the video too, and lets it go when it resumes.
    const onWaiting = () => video()?.pause()
    const onPlaying = () => {
      void video()?.play().catch(() => undefined)
    }
    const onSeeked = () => {
      setCurrentMs(clockMs(audio.currentTime))
      const v = video()
      if (v) v.currentTime = audio.currentTime
    }
    const onTime = () => {
      if (audio.paused) setCurrentMs(clockMs(audio.currentTime))
    }
    const onMeta = () => setDurationMs(Number.isFinite(audio.duration) ? audio.duration * 1000 : 0)

    audio.addEventListener('play', onPlay)
    audio.addEventListener('pause', onPause)
    audio.addEventListener('ended', onPause)
    audio.addEventListener('waiting', onWaiting)
    audio.addEventListener('playing', onPlaying)
    audio.addEventListener('seeked', onSeeked)
    audio.addEventListener('timeupdate', onTime)
    audio.addEventListener('loadedmetadata', onMeta)
    return () => {
      audio.removeEventListener('play', onPlay)
      audio.removeEventListener('pause', onPause)
      audio.removeEventListener('ended', onPause)
      audio.removeEventListener('waiting', onWaiting)
      audio.removeEventListener('playing', onPlaying)
      audio.removeEventListener('seeked', onSeeked)
      audio.removeEventListener('timeupdate', onTime)
      audio.removeEventListener('loadedmetadata', onMeta)
    }
  }, [])

  // While playing, read the clock every frame and keep the video close to it.
  useEffect(() => {
    if (!playing) return
    let frame = 0
    const tick = () => {
      const audio = audioRef.current
      if (audio) {
        setCurrentMs(clockMs(audio.currentTime))
        const v = videoRef.current
        // A seeking or buffering video is left alone, or it would be reseeked
        // every frame and never catch up.
        if (v && !v.seeking && v.readyState >= HAVE_FUTURE_DATA) {
          const target = videoSeekTarget(audio.currentTime, v.currentTime)
          if (target !== null) v.currentTime = target
        }
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing])

  const toggle = () => {
    const audio = audioRef.current
    if (!audio || !audio.currentSrc) return
    if (audio.paused) void audio.play()
    else audio.pause()
  }

  const seek = (ms: number) => {
    const audio = audioRef.current
    if (!audio || !audio.currentSrc) return
    audio.currentTime = ms / 1000
    setCurrentMs(ms)
  }

  /** Line a newly loaded video up with the audio. */
  const onVideoReady = () => {
    const audio = audioRef.current
    const v = videoRef.current
    if (!audio || !v) return
    v.currentTime = audio.currentTime
    if (!audio.paused) void v.play().catch(() => undefined)
  }

  return { audioRef, videoRef, playing, currentMs, durationMs, toggle, seek, onVideoReady }
}
