import { Link, useParams } from 'react-router'
import { ArrowLeftIcon, ExternalLinkIcon, RotateCwIcon } from 'lucide-react'
import { ErrorCard } from '@/components/generator/ErrorCard'
import { ProgressView } from '@/components/generator/ProgressView'
import { VideoCard } from '@/components/generator/VideoCard'
import { NotesEditor } from '@/components/results/NotesEditor'
import { ReviewView } from '@/components/review/ReviewView'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from '@/components/ui/empty'
import { Skeleton } from '@/components/ui/skeleton'
import { useConfirmRegenerate } from '@/hooks/useConfirmRegenerate'
import { useJob, useRegenerateJob } from '@/hooks/useJobs'
import { useJobEvents } from '@/hooks/useJobEvents'
import { canceledWithoutResult, hasResult, rerunNotice } from '@/lib/job'
import { watchUrl } from '@/lib/youtube'

export function JobPage() {
  const { id } = useParams<{ id: string }>()
  const { data: job, isPending, isError, error } = useJob(id ?? null)
  const regenerate = useRegenerateJob()
  const { confirm, dialog } = useConfirmRegenerate()

  const live = job && (job.status === 'queued' || job.status === 'running') ? job.id : null
  useJobEvents(live)

  if (isPending) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-36 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    )
  }

  if (isError) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyTitle>Job not found</EmptyTitle>
          <EmptyDescription>{error.message}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" asChild className="w-fit">
          <Link to="/history">
            <ArrowLeftIcon data-icon="inline-start" />
            Back to history
          </Link>
        </Button>
        <Button variant="outline" size="sm" asChild>
          <a href={watchUrl(job.video.video_id)} target="_blank" rel="noreferrer">
            <ExternalLinkIcon data-icon="inline-start" />
            Open on YouTube
          </a>
        </Button>
      </div>

      <VideoCard video={job.video} />

      {job.status === 'queued' || job.status === 'running' ? <ProgressView job={job} /> : null}

      {job.status === 'failed' && job.error ? (
        <ErrorCard
          error={job.error}
          jobId={job.id}
          retrying={regenerate.isPending}
          onRetry={() => confirm(job.edited, () => regenerate.mutate(job.id))}
        />
      ) : null}

      {canceledWithoutResult(job) ? (
        <Empty>
          <EmptyHeader>
            <EmptyTitle>Job canceled</EmptyTitle>
            <EmptyDescription>Regenerate to make subtitles for this video.</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button size="sm" disabled={regenerate.isPending} onClick={() => regenerate.mutate(job.id)}>
              <RotateCwIcon data-icon="inline-start" />
              Regenerate
            </Button>
          </EmptyContent>
        </Empty>
      ) : null}

      {rerunNotice(job) ? (
        <Alert>
          <AlertDescription>{rerunNotice(job)}</AlertDescription>
        </Alert>
      ) : null}

      {hasResult(job) ? <ReviewView key={job.id} job={job} /> : null}

      {job.translate_mode === 'llm' ? <NotesEditor key={job.id} job={job} /> : null}
      {dialog}
    </div>
  )
}
