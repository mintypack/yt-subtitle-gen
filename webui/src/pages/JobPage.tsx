import { Link, useParams } from 'react-router'
import { ArrowLeftIcon } from 'lucide-react'
import { ErrorCard } from '@/components/generator/ErrorCard'
import { ProgressView } from '@/components/generator/ProgressView'
import { VideoCard } from '@/components/generator/VideoCard'
import { ResultsView } from '@/components/results/ResultsView'
import { Button } from '@/components/ui/button'
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from '@/components/ui/empty'
import { Skeleton } from '@/components/ui/skeleton'
import { useJob, useRegenerateJob } from '@/hooks/useJobs'
import { useJobEvents } from '@/hooks/useJobEvents'

export function JobPage() {
  const { id } = useParams<{ id: string }>()
  const { data: job, isPending, isError, error } = useJob(id ?? null)
  const regenerate = useRegenerateJob()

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
      <Button variant="ghost" size="sm" asChild className="w-fit">
        <Link to="/history">
          <ArrowLeftIcon data-icon="inline-start" />
          Back to history
        </Link>
      </Button>

      <VideoCard video={job.video} />

      {job.status === 'queued' || job.status === 'running' ? <ProgressView job={job} /> : null}

      {job.status === 'failed' && job.error ? (
        <ErrorCard
          error={job.error}
          jobId={job.id}
          retrying={regenerate.isPending}
          onRetry={() => regenerate.mutate(job.id)}
        />
      ) : null}

      {job.status === 'done' ? <ResultsView job={job} /> : null}
    </div>
  )
}
