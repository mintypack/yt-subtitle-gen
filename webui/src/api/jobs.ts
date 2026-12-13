import { api, url } from './client'
import type { Cue, Job, JobCreate, JobListParams, JobPage, OutputFormat } from './types'

export function createJob(body: JobCreate) {
  return api.post<Job>('/jobs', body)
}

export function listJobs(params: JobListParams) {
  return api.get<JobPage>('/jobs', { ...params })
}

export function getJob(id: string) {
  return api.get<Job>(`/jobs/${id}`)
}

export function cancelJob(id: string) {
  return api.post<Job>(`/jobs/${id}/cancel`)
}

export function regenerateJob(id: string) {
  return api.post<Job>(`/jobs/${id}/regenerate`)
}

/** Regenerate after replacing the job's context notes; null clears them. */
export function regenerateWithNotes(id: string, contextNotes: string | null) {
  return api.post<Job>(`/jobs/${id}/regenerate`, { context_notes: contextNotes })
}

export function deleteJob(id: string) {
  return api.delete<void>(`/jobs/${id}`)
}

export function editCue(id: string, index: number, track: string, text: string) {
  return api.patch<Cue>(`/jobs/${id}/cues/${index}`, { track, text })
}

/** Download is a plain navigation so the browser handles Content-Disposition. */
export function downloadUrl(id: string, track: string, format: OutputFormat) {
  return url(`/jobs/${id}/download`, { track, format })
}

export function eventsUrl(id: string) {
  return url(`/jobs/${id}/events`)
}
