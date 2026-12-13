import { useState } from 'react'
import { LinkIcon } from 'lucide-react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import type { JobCreate } from '@/api/types'
import { ErrorCard } from '@/components/generator/ErrorCard'
import { MetadataPhase } from '@/components/generator/MetadataPhase'
import { ProgressView } from '@/components/generator/ProgressView'
import { SeenBeforeBanner } from '@/components/generator/SeenBeforeBanner'
import { VideoCard } from '@/components/generator/VideoCard'
import { ReviewView } from '@/components/review/ReviewView'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from '@/components/ui/empty'
import { InputGroup, InputGroupAddon, InputGroupInput } from '@/components/ui/input-group'
import { Skeleton } from '@/components/ui/skeleton'
import { useConfirmRegenerate } from '@/hooks/useConfirmRegenerate'
import { useCreateJob, useJob, useRegenerateJob } from '@/hooks/useJobs'
import { useJobEvents } from '@/hooks/useJobEvents'
import { useSettings } from '@/hooks/useSettings'
import { useInspectVideo } from '@/hooks/useVideos'
import { canceledWithoutResult, hasResult, rerunNotice } from '@/lib/job'
import { isYouTubeUrl } from '@/lib/youtube'

const STEPS = [
  'Paste a URL',
  'We fetch and transcribe',
  'Translate and compare',
  'Export SRT',
]

export function GeneratorPage() {
  const [url, setUrl] = useState('')
  const [jobId, setJobId] = useState<string | null>(null)

  const inspect = useInspectVideo(url)
  const { data: settings } = useSettings()
  const createJob = useCreateJob()
  const regenerate = useRegenerateJob()
  const { confirm, dialog } = useConfirmRegenerate()
  const { data: job } = useJob(jobId)
  useJobEvents(job && ['done', 'failed', 'canceled'].includes(job.status) ? null : jobId)

  const video = inspect.data
  const looksValid = isYouTubeUrl(url)
  const showUrlError = url.trim().length > 0 && !looksValid

  const submit = (payload: Omit<JobCreate, 'url'>) => {
    createJob.mutate(
      { url: url.trim(), ...payload },
      {
        onSuccess: (created) => setJobId(created.id),
        onError: (error) => toast.error(error.message),
      },
    )
  }

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight text-balance">
            Subtitles for any YouTube video
          </h1>
          <p className="mt-2 max-w-prose text-muted-foreground">
            Transcribe in the original language, translate with AI, and export clean SRT files side
            by side.
          </p>
        </div>

        <InputGroup className="max-w-2xl">
          <InputGroupAddon>
            <LinkIcon />
          </InputGroupAddon>
          <InputGroupInput
            value={url}
            onChange={(event) => {
              setUrl(event.target.value)
              setJobId(null)
            }}
            placeholder="Paste a YouTube URL"
            aria-label="YouTube URL"
            aria-invalid={showUrlError || undefined}
          />
        </InputGroup>

        {showUrlError ? (
          <p className="text-sm text-destructive">
            That does not look like a YouTube link. Check the URL and try again.
          </p>
        ) : null}

        {inspect.isError ? (
          <ErrorCard
            error={{
              code: inspect.error instanceof ApiError ? inspect.error.code : 'network',
              message: inspect.error.message,
              detail: null,
              step: null,
            }}
          />
        ) : null}
      </section>

      {inspect.isPending && looksValid ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : null}

      {video ? <VideoCard video={video} /> : null}

      {video?.cached_job && !jobId ? (
        <SeenBeforeBanner
          cached={video.cached_job}
          regenerating={regenerate.isPending}
          onRegenerate={() =>
            confirm(video.cached_job!.edited, () =>
              regenerate.mutate(video.cached_job!.job_id, {
                onSuccess: (updated) => setJobId(updated.id),
                onError: (error) => toast.error(error.message),
              }),
            )
          }
        />
      ) : null}

      {video && !jobId ? (
        <MetadataPhase
          key={video.video_id}
          video={video}
          settings={settings}
          onSubmit={submit}
          submitting={createJob.isPending}
        />
      ) : null}

      {job && (job.status === 'queued' || job.status === 'running') ? (
        <ProgressView job={job} />
      ) : null}

      {job?.status === 'failed' && job.error ? (
        <ErrorCard
          error={job.error}
          jobId={job.id}
          retrying={regenerate.isPending}
          onRetry={() => confirm(job.edited, () => regenerate.mutate(job.id))}
        />
      ) : null}

      {job && canceledWithoutResult(job) ? (
        <Empty>
          <EmptyHeader>
            <EmptyTitle>Job canceled</EmptyTitle>
            <EmptyDescription>Start again to generate subtitles for this video.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : null}

      {job && rerunNotice(job) ? (
        <Alert>
          <AlertDescription>{rerunNotice(job)}</AlertDescription>
        </Alert>
      ) : null}

      {job && hasResult(job) ? <ReviewView key={job.id} job={job} /> : null}

      {!url.trim() ? (
        <Empty className="border border-dashed border-border">
          <EmptyHeader>
            <EmptyTitle>Drop a link above to begin</EmptyTitle>
            <EmptyDescription>
              {STEPS.map((step, index) => (
                <span key={step}>
                  {index > 0 ? ' · ' : ''}
                  {index + 1}. {step}
                </span>
              ))}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : null}
      {dialog}
    </div>
  )
}
