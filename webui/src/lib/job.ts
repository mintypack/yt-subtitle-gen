import type { Job } from '@/api/types'

type ResultState = Pick<Job, 'status' | 'cues'>

/** Whether the job has subtitles to show and is not being worked on right now. */
export function hasResult(job: ResultState): boolean {
  const live = job.status === 'queued' || job.status === 'running'
  return !live && job.cues.length > 0
}

/** The note shown above a previous result after a re-run that did not finish. */
export function rerunNotice(job: ResultState): string | null {
  if (job.cues.length === 0) return null
  if (job.status === 'canceled') return 'Regeneration canceled. Showing the previous result.'
  // Also covers a first run whose translation failed but whose transcript was kept.
  if (job.status === 'failed') return 'This run failed. Showing the last saved result.'
  return null
}

/** Whether a canceled job has no earlier result to show in its place. */
export function canceledWithoutResult(job: ResultState): boolean {
  return job.status === 'canceled' && job.cues.length === 0
}
