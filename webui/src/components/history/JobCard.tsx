import { Link } from 'react-router'
import { ArrowRightIcon, ExternalLinkIcon, RotateCwIcon, Trash2Icon, XIcon } from 'lucide-react'
import type { JobStatus, JobSummary } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Spinner } from '@/components/ui/spinner'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { languageBadge } from '@/lib/lang'
import { formatDuration, formatRelative } from '@/lib/time'
import { watchUrl } from '@/lib/youtube'

const STATUS: Record<JobStatus, { label: string; variant: 'success' | 'warning' | 'destructive' | 'secondary' }> = {
  done: { label: 'Done', variant: 'success' },
  running: { label: 'Processing', variant: 'warning' },
  queued: { label: 'Queued', variant: 'secondary' },
  failed: { label: 'Failed', variant: 'destructive' },
  canceled: { label: 'Canceled', variant: 'secondary' },
}

interface Props {
  job: JobSummary
  onRegenerate: (id: string) => void
  onDelete: (id: string) => void
  onCancel: (id: string) => void
  busy: boolean
}

export function JobCard({ job, onRegenerate, onDelete, onCancel, busy }: Props) {
  const status = STATUS[job.status]
  const active = job.status === 'running' || job.status === 'queued'

  return (
    <Card className="flex flex-col gap-4 p-3 sm:flex-row sm:items-center">
      <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-lg bg-muted sm:w-36">
        {job.thumbnail ? (
          <img src={job.thumbnail} alt="" className="size-full object-cover" loading="lazy" />
        ) : null}
        {job.duration_ms !== null ? (
          <span className="absolute right-1 bottom-1 rounded bg-foreground/85 px-1 py-0.5 text-[0.65rem] text-background">
            {formatDuration(job.duration_ms)}
          </span>
        ) : null}
      </div>

      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <Link to={`/job/${job.id}`} className="truncate font-medium hover:underline">
          {job.title}
        </Link>
        <p className="text-sm text-muted-foreground">
          {[job.channel, formatRelative(job.created_at)].filter(Boolean).join(' · ')}
        </p>
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <Badge variant="outline">{languageBadge(job.source_lang)}</Badge>
          {job.translate_mode === 'none' ? (
            <Badge variant="secondary">Transcript only</Badge>
          ) : (
            <>
              <ArrowRightIcon className="size-3 text-muted-foreground" />
              <Badge>{languageBadge(job.target_lang)}</Badge>
            </>
          )}
          {job.tracks
            .filter((track) => track.kind === 'generated')
            .map((track) => (
              <Badge key={track.id} variant="secondary">
                {track.label}
              </Badge>
            ))}
        </div>
      </div>

      <Badge variant={status.variant} className="shrink-0">
        {active ? <Spinner className="size-3" /> : null}
        {status.label}
      </Badge>

      <div className="flex shrink-0 items-center gap-1">
        <Button size="sm" variant="outline" asChild>
          <a href={watchUrl(job.video_id)} target="_blank" rel="noreferrer">
            <ExternalLinkIcon data-icon="inline-start" />
            Open on YouTube
          </a>
        </Button>
        <Button size="sm" asChild>
          <Link to={`/job/${job.id}`}>{job.status === 'done' ? 'Open' : 'View'}</Link>
        </Button>

        {active ? (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                size="icon-sm"
                variant="ghost"
                onClick={() => onCancel(job.id)}
                disabled={busy}
                aria-label="Cancel job"
              >
                <XIcon />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Cancel</TooltipContent>
          </Tooltip>
        ) : (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                size="icon-sm"
                variant="ghost"
                onClick={() => onRegenerate(job.id)}
                disabled={busy}
                aria-label={job.status === 'failed' ? 'Retry job' : 'Regenerate job'}
              >
                <RotateCwIcon />
              </Button>
            </TooltipTrigger>
            <TooltipContent>{job.status === 'failed' ? 'Retry' : 'Regenerate'}</TooltipContent>
          </Tooltip>
        )}

        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              size="icon-sm"
              variant="ghost"
              onClick={() => onDelete(job.id)}
              disabled={busy}
              aria-label="Delete job"
            >
              <Trash2Icon />
            </Button>
          </TooltipTrigger>
          <TooltipContent>Delete</TooltipContent>
        </Tooltip>
      </div>
    </Card>
  )
}
