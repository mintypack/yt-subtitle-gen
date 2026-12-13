import { useEffect, useMemo, useState } from 'react'
import { DownloadIcon, PauseIcon, PlayIcon } from 'lucide-react'
import { toast } from 'sonner'
import { mediaUrl } from '@/api/jobs'
import type { Job } from '@/api/types'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { Slider } from '@/components/ui/slider'
import { Spinner } from '@/components/ui/spinner'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { useFetchMedia } from '@/hooks/useJobs'
import { usePlayback } from '@/hooks/usePlayback'
import { useSettings } from '@/hooks/useSettings'
import { languageBadge } from '@/lib/lang'
import {
  type AudioSourceId,
  activeCue,
  audioSources,
  canFetchMedia,
  defaultTracks,
  mediaNotice,
} from '@/lib/player'
import { formatDuration } from '@/lib/time'

export interface SeekRequest {
  ms: number
  /** Bumped on every request, so asking for the same spot twice still seeks. */
  n: number
}

interface Props {
  job: Job
  seekRequest: SeekRequest | null
  onActiveChange: (index: number | null) => void
}

export function ReviewPlayer({ job, seekRequest, onActiveChange }: Props) {
  const { data: settings } = useSettings()
  const fetchMedia = useFetchMedia(job.id)
  const sources = audioSources(job)
  const [sourceId, setSourceId] = useState<AudioSourceId>('original')
  const source = sources.some((s) => s.id === sourceId) ? sourceId : 'original'
  const src = job.media.audio ? mediaUrl(job.id, source === 'original' ? 'audio' : 'cleaned') : null
  const { audioRef, videoRef, playing, currentMs, durationMs, toggle, seek, onVideoReady } =
    usePlayback(src)

  const [overlay, setOverlay] = useState<string[]>(() => defaultTracks(job.tracks))
  const cueByIndex = useMemo(() => new Map(job.cues.map((cue) => [cue.index, cue])), [job.cues])
  const active = activeCue(job.cues, currentMs)
  const activeText = active === null ? undefined : cueByIndex.get(active)?.text

  useEffect(() => onActiveChange(active), [active, onActiveChange])

  useEffect(() => {
    if (seekRequest) seek(seekRequest.ms)
    // seek is recreated every render; only a new request should move the playhead.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seekRequest])

  const notice = mediaNotice(job, settings?.media.download_video ?? false)
  const canFetch = canFetchMedia(job, settings?.media.download_video ?? false)
  const duration = durationMs || job.video.duration_ms || 0

  const fetch = () =>
    fetchMedia.mutate(undefined, { onError: (error) => toast.error(error.message) })

  return (
    <Card className="flex flex-col gap-4 p-4">
      <div className="relative aspect-video overflow-hidden rounded-md bg-black">
        {job.media.video ? (
          <video
            ref={videoRef}
            src={mediaUrl(job.id, 'video')}
            muted
            playsInline
            preload="auto"
            onLoadedMetadata={onVideoReady}
            className="size-full object-contain"
          />
        ) : (
          <div className="flex size-full items-center justify-center text-sm text-white/60">
            {job.media.audio ? 'Audio only' : 'No media'}
          </div>
        )}

        {activeText ? (
          <div className="absolute inset-x-0 bottom-4 flex flex-col items-center gap-1 px-4">
            {overlay.map((trackId) =>
              activeText[trackId] ? (
                <span
                  key={trackId}
                  className="rounded bg-black/75 px-2 py-0.5 text-center text-base text-white"
                >
                  {activeText[trackId]}
                </span>
              ) : null,
            )}
          </div>
        ) : null}
      </div>

      <audio ref={audioRef} preload="metadata" className="hidden" />

      {notice ? (
        <Alert>
          <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
            <span>{notice}</span>
            {canFetch ? (
              <Button size="sm" onClick={fetch} disabled={fetchMedia.isPending}>
                {fetchMedia.isPending ? (
                  <Spinner data-icon="inline-start" />
                ) : (
                  <DownloadIcon data-icon="inline-start" />
                )}
                Fetch media
              </Button>
            ) : null}
          </AlertDescription>
        </Alert>
      ) : null}

      {job.media.audio ? (
        <>
          <div className="relative py-2">
            {duration > 0
              ? job.cues.map((cue) => (
                  <span
                    key={cue.index}
                    aria-hidden
                    className="pointer-events-none absolute top-0 h-1 w-px bg-muted-foreground/50"
                    style={{ left: `${(cue.start_ms / duration) * 100}%` }}
                  />
                ))
              : null}
            <Slider
              aria-label="Playback position"
              min={0}
              max={duration || 1}
              step={100}
              value={[Math.min(currentMs, duration || 1)]}
              onValueChange={([ms]) => seek(ms)}
            />
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <Button
              size="icon"
              onClick={toggle}
              aria-label={playing ? 'Pause' : 'Play'}
            >
              {playing ? <PauseIcon /> : <PlayIcon />}
            </Button>
            <span className="font-mono text-sm text-muted-foreground tabular-nums">
              {formatDuration(currentMs)} / {formatDuration(duration)}
            </span>
          </div>

          <div className="flex flex-wrap items-start gap-6">
            <div className="flex flex-col gap-2">
              <span className="text-sm font-medium">Audio</span>
              <RadioGroup
                value={source}
                onValueChange={(value) => setSourceId(value as AudioSourceId)}
                className="flex flex-wrap gap-4"
              >
                {sources.map((s) => (
                  <Label key={s.id} htmlFor={`audio-source-${s.id}`} className="gap-2 font-normal">
                    <RadioGroupItem value={s.id} id={`audio-source-${s.id}`} />
                    {s.label}
                  </Label>
                ))}
              </RadioGroup>
            </div>

            <div className="flex flex-col gap-2">
              <span className="text-sm font-medium">Subtitles</span>
              <ToggleGroup
                type="multiple"
                variant="outline"
                size="sm"
                value={overlay}
                onValueChange={setOverlay}
                aria-label="Subtitles shown on the player"
              >
                {job.tracks.map((track) => (
                  <ToggleGroupItem key={track.id} value={track.id} title={track.label}>
                    {languageBadge(track.lang)}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            </div>
          </div>
        </>
      ) : null}
    </Card>
  )
}
