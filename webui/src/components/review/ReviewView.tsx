import { useCallback, useState } from 'react'
import type { Job } from '@/api/types'
import { ResultsView } from '@/components/results/ResultsView'
import { ReviewPlayer, type SeekRequest } from './ReviewPlayer'

/** The player beside the cue list on wide screens, stacked on narrow ones. */
export function ReviewView({ job }: { job: Job }) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null)
  const [seekRequest, setSeekRequest] = useState<SeekRequest | null>(null)

  const select = useCallback(
    (index: number) => {
      setActiveIndex(index)
      const cue = job.cues.find((c) => c.index === index)
      if (cue) setSeekRequest((last) => ({ ms: cue.start_ms, n: (last?.n ?? 0) + 1 }))
    },
    [job.cues],
  )

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:items-start">
      <ReviewPlayer job={job} seekRequest={seekRequest} onActiveChange={setActiveIndex} />
      <ResultsView job={job} activeIndex={activeIndex} onSelect={select} />
    </div>
  )
}
