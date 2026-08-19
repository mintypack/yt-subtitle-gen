import { CheckIcon } from 'lucide-react'
import type { Job, JobStep } from '@/api/types'
import { Card, CardContent } from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import { Spinner } from '@/components/ui/spinner'
import { useSettings } from '@/hooks/useSettings'
import { languageName } from '@/lib/lang'
import { formatEta } from '@/lib/time'
import { cn } from '@/lib/utils'

const ORDER: JobStep[] = [
  'fetch',
  'isolate',
  'transcribe',
  'align',
  'verify',
  'translate',
  'review',
  'build',
]

function label(step: JobStep, job: Job): string {
  switch (step) {
    case 'fetch':
      return job.transcribe_mode === 'whisper'
        ? 'Fetching audio'
        : 'Fetching the published caption'
    case 'isolate':
      return 'Isolating vocals'
    case 'transcribe':
      return job.transcribe_mode === 'whisper'
        ? 'Transcribing audio'
        : 'Loading the published caption'
    case 'align':
      return 'Aligning word timings'
    case 'verify':
      return 'Verifying the transcript'
    case 'translate':
      return job.translate_mode === 'llm'
        ? `Translating to ${languageName(job.target_lang)}`
        : 'Loading the published translation'
    case 'review':
      return 'Reviewing the translation'
    case 'build':
      return 'Building subtitle files'
  }
}

export function ProgressView({ job }: { job: Job }) {
  const { data: settings } = useSettings()

  const planned = new Set<JobStep>(['fetch', 'build'])
  if (job.translate_mode !== 'none') planned.add('translate')
  if (job.transcribe_mode === 'whisper') {
    planned.add('transcribe')
    if (settings?.transcription.isolate_vocals) planned.add('isolate')
    if (settings?.transcription.word_alignment !== false) planned.add('align')
    if (settings?.transcription.verify_with_api) planned.add('verify')
  }
  if (job.translate_mode === 'llm' && settings?.translation.review_pass) planned.add('review')
  // A step the backend actually reached always shows, even if the plan missed it.
  if (job.step) planned.add(job.step)

  const steps = ORDER.filter((step) => planned.has(step))
  const currentIndex = job.step ? ORDER.indexOf(job.step) : -1
  const { done, total, eta_ms } = job.progress
  const percent = total > 0 ? Math.round((done / total) * 100) : 0

  return (
    <Card>
      <CardContent className="flex flex-col gap-1 py-2">
        {steps.map((step) => {
          const index = ORDER.indexOf(step)
          const state =
            job.status === 'done' || index < currentIndex
              ? 'done'
              : index === currentIndex
                ? 'active'
                : 'todo'
          const active = state === 'active'

          return (
            <div
              key={step}
              className={cn('flex items-start gap-3 py-2', state === 'todo' && 'opacity-50')}
            >
              <span
                className={cn(
                  'flex size-7 shrink-0 items-center justify-center rounded-full border',
                  state === 'done' && 'border-success bg-success text-success-foreground',
                  active && 'border-primary text-primary',
                )}
              >
                {state === 'done' ? (
                  <CheckIcon className="size-4" />
                ) : active ? (
                  <Spinner className="size-4" />
                ) : (
                  <span className="text-xs">{steps.indexOf(step) + 1}</span>
                )}
              </span>

              <div className="flex min-w-0 flex-1 flex-col gap-1 pt-0.5">
                <span className={cn('text-sm font-medium', active && 'text-primary')}>
                  {label(step, job)}
                </span>
                {active && total > 0 ? (
                  <>
                    <Progress value={percent} className="max-w-sm" />
                    <span className="text-xs text-muted-foreground">
                      {done} of {total} cues
                      {eta_ms ? ` · ${formatEta(eta_ms)}` : ''}
                    </span>
                  </>
                ) : null}
              </div>
            </div>
          )
        })}
      </CardContent>
    </Card>
  )
}
