import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { eventsUrl } from '@/api/jobs'
import type { Job, JobEvent } from '@/api/types'
import { jobKey, jobsKey } from './keys'

const TERMINAL = new Set(['done', 'failed', 'canceled'])

/**
 * Streams GET /jobs/:id/events into the ['job', id] cache so every consumer of
 * useJob re-renders on progress without polling.
 *
 * The backend sends a full `snapshot` first, then `step`/`progress` deltas, then a
 * terminal event. Deltas are patched onto the cached job; the terminal event
 * triggers a refetch because only the full job carries the finished cues.
 */
export function useJobEvents(jobId: string | null) {
  const queryClient = useQueryClient()
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    if (!jobId) return

    const source = new EventSource(eventsUrl(jobId))
    const patch = (update: (job: Job) => Job) => {
      queryClient.setQueryData<Job>(jobKey(jobId), (job) => (job ? update(job) : job))
    }

    const on = (name: string, handler: (event: JobEvent) => void) => {
      const listener = (event: MessageEvent<string>) => {
        try {
          handler({ ...JSON.parse(event.data), type: name } as JobEvent)
        } catch {
          // A malformed frame should not tear down the stream.
        }
      }
      source.addEventListener(name, listener)
    }

    source.onopen = () => setConnected(true)
    source.onerror = () => setConnected(false)

    source.addEventListener('snapshot', (event: MessageEvent<string>) => {
      queryClient.setQueryData<Job>(jobKey(jobId), JSON.parse(event.data) as Job)
    })

    on('step', (event) => {
      if (event.type !== 'step') return
      patch((job) => ({ ...job, step: event.step, status: event.status }))
    })

    on('progress', (event) => {
      if (event.type !== 'progress') return
      patch((job) => ({
        ...job,
        step: event.step,
        progress: { ...job.progress, done: event.done, total: event.total },
      }))
    })

    for (const name of TERMINAL) {
      on(name, () => {
        source.close()
        setConnected(false)
        queryClient.invalidateQueries({ queryKey: jobKey(jobId) })
        queryClient.invalidateQueries({ queryKey: jobsKey() })
      })
    }

    return () => {
      source.close()
      setConnected(false)
    }
  }, [jobId, queryClient])

  return { connected }
}
