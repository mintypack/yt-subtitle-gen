import { TriangleAlertIcon } from 'lucide-react'
import type { JobError } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

/** Titles for the codes from backend/app/worker/pipeline.py::_classify and startup recovery. */
const TITLES: Record<string, string> = {
  url: 'That link did not work',
  private: 'Video unavailable',
  fetch: 'Could not download the video',
  translate: 'Translation failed',
  network: 'Could not reach the provider',
  transcribe: 'Transcription failed',
  interrupted: 'Interrupted by a restart',
}

interface Props {
  error: JobError
  onRetry?: () => void
  retrying?: boolean
  jobId?: string
}

export function ErrorCard({ error, onRetry, retrying, jobId }: Props) {
  const detail = [
    error.detail,
    jobId ? `job ${jobId}` : null,
    error.step ? `step: ${error.step}` : null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <Card className="border-destructive/40">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-destructive">
          <TriangleAlertIcon className="size-5" />
          {TITLES[error.code] ?? 'Something went wrong'}
        </CardTitle>
        <CardDescription>{error.message}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {detail ? (
          <pre className="overflow-x-auto rounded-lg bg-muted px-3 py-2 font-mono text-xs text-muted-foreground">
            {detail}
          </pre>
        ) : null}
        {onRetry ? (
          <div>
            <Button onClick={onRetry} disabled={retrying}>
              Try again
            </Button>
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}
