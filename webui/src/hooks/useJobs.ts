import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  cancelJob,
  createJob,
  deleteJob,
  editCue,
  fetchMedia,
  getJob,
  listJobs,
  regenerateJob,
  regenerateWithNotes,
} from '@/api/jobs'
import type { Cue, Job, JobCreate, JobListParams } from '@/api/types'
import { withCueEdit } from '@/lib/job'
import { jobKey, jobsKey } from './keys'

export function useJob(id: string | null) {
  return useQuery({
    queryKey: jobKey(id ?? ''),
    queryFn: () => getJob(id as string),
    enabled: Boolean(id),
  })
}

export function useJobs(params: JobListParams) {
  return useQuery({
    queryKey: jobsKey(params),
    queryFn: () => listJobs(params),
    // History shows a running job's status; a slow poll keeps it honest without SSE.
    refetchInterval: 15_000,
  })
}

export function useCreateJob() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: JobCreate) => createJob(body),
    onSuccess: (job) => {
      queryClient.setQueryData<Job>(jobKey(job.id), job)
      queryClient.invalidateQueries({ queryKey: jobsKey() })
    },
  })
}

/** Cancel, regenerate and delete all invalidate the same two places. */
function useJobAction<T>(action: (id: string) => Promise<T>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: action,
    onSuccess: (_result, id) => {
      queryClient.invalidateQueries({ queryKey: jobKey(id) })
      queryClient.invalidateQueries({ queryKey: jobsKey() })
    },
  })
}

export const useCancelJob = () => useJobAction(cancelJob)
export const useRegenerateJob = () => useJobAction(regenerateJob)

export function useRegenerateWithNotes(jobId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (contextNotes: string | null) => regenerateWithNotes(jobId, contextNotes),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: jobKey(jobId) })
      queryClient.invalidateQueries({ queryKey: jobsKey() })
    },
  })
}
export const useDeleteJob = () => useJobAction(deleteJob)

export function useFetchMedia(jobId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => fetchMedia(jobId),
    onSuccess: (job) => queryClient.setQueryData<Job>(jobKey(jobId), job),
  })
}

/** History cards and the seen-before banner both read whether a job was edited. */
export function invalidateAfterEdit(queryClient: QueryClient) {
  queryClient.invalidateQueries({ queryKey: jobsKey() })
  queryClient.invalidateQueries({ queryKey: ['inspect'] })
}

export function useEditCue(jobId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ index, track, text }: { index: number; track: string; text: string }) =>
      editCue(jobId, index, track, text),
    // Optimistic so the cell commits instantly; rolled back if the write fails.
    onMutate: async ({ index, track, text }) => {
      await queryClient.cancelQueries({ queryKey: jobKey(jobId) })
      const previous = queryClient.getQueryData<Job>(jobKey(jobId))
      queryClient.setQueryData<Job>(jobKey(jobId), (job) =>
        job ? withCueEdit(job, index, track, text) : job,
      )
      return { previous }
    },
    onError: (_error, _variables, context) => {
      if (context?.previous) queryClient.setQueryData(jobKey(jobId), context.previous)
    },
    onSuccess: (cue: Cue) => {
      queryClient.setQueryData<Job>(jobKey(jobId), (job) =>
        job
          ? { ...job, cues: job.cues.map((c) => (c.index === cue.index ? cue : c)) }
          : job,
      )
      invalidateAfterEdit(queryClient)
    },
  })
}
