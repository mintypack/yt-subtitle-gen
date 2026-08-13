import type { VideoMetadata } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { formatCompact, formatCount, formatDuration } from '@/lib/time'

export function VideoCard({ video }: { video: VideoMetadata }) {
  const stats = [
    video.views !== null ? `${formatCount(video.views)} views` : null,
    video.uploaded_at ? `Uploaded ${new Date(video.uploaded_at).toLocaleDateString()}` : null,
  ].filter(Boolean)

  return (
    <Card className="flex flex-col gap-4 p-4 sm:flex-row">
      <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-lg bg-muted sm:w-56">
        {video.thumbnail ? (
          <img
            src={video.thumbnail}
            alt=""
            className="size-full object-cover"
            loading="lazy"
          />
        ) : null}
        {video.duration_ms !== null ? (
          <span className="absolute right-1.5 bottom-1.5 rounded bg-foreground/85 px-1.5 py-0.5 text-xs text-background">
            {formatDuration(video.duration_ms)}
          </span>
        ) : null}
      </div>

      <div className="flex min-w-0 flex-col gap-1.5">
        <h2 className="text-lg leading-snug font-semibold">{video.title}</h2>
        {video.channel ? (
          <p className="text-sm text-muted-foreground">
            {video.channel}
            {video.subscribers !== null ? ` · ${formatCompact(video.subscribers)} subscribers` : ''}
          </p>
        ) : null}
        {stats.length > 0 ? (
          <p className="text-sm text-muted-foreground">{stats.join(' · ')}</p>
        ) : null}
        {/* A job's video block is rebuilt from its own columns and carries no
            inventory, so these only show on the inspect result. */}
        <div className="mt-auto flex flex-wrap items-center gap-2 pt-2 empty:pt-0">
          {video.audio_streams.length > 0 ? (
            <Badge variant="outline">
              {video.audio_streams.length} audio stream{video.audio_streams.length === 1 ? '' : 's'}
            </Badge>
          ) : null}
          {video.caption_tracks.length > 0 ? (
            <Badge variant="outline">
              {video.caption_tracks.length} caption track
              {video.caption_tracks.length === 1 ? '' : 's'}
            </Badge>
          ) : null}
        </div>
      </div>
    </Card>
  )
}
