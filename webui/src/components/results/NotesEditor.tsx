import { useState } from 'react'
import { RotateCwIcon } from 'lucide-react'
import { toast } from 'sonner'
import type { Job } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Spinner } from '@/components/ui/spinner'
import { Textarea } from '@/components/ui/textarea'
import { useConfirmRegenerate } from '@/hooks/useConfirmRegenerate'
import { useRegenerateWithNotes } from '@/hooks/useJobs'

/**
 * The job's context notes. Saving reruns the job; when only the notes changed,
 * the backend reuses the transcript and redoes just the translation.
 */
export function NotesEditor({ job }: { job: Job }) {
  const [notes, setNotes] = useState(job.context_notes ?? '')
  const regenerate = useRegenerateWithNotes(job.id)
  const { confirm, dialog } = useConfirmRegenerate()
  const live = job.status === 'queued' || job.status === 'running'

  return (
    <Card>
      <CardHeader>
        <CardTitle>Context notes</CardTitle>
        <CardDescription>
          Names, terms or background for the translator. Saving translates again without
          re-running Whisper.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Textarea
          aria-label="Context notes"
          rows={3}
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
        <Button
          size="sm"
          className="w-fit"
          disabled={live || regenerate.isPending}
          onClick={() =>
            confirm(job.edited, () =>
              regenerate.mutate(notes.trim() || null, {
                onError: (error) => toast.error(error.message),
              }),
            )
          }
        >
          {regenerate.isPending ? (
            <Spinner data-icon="inline-start" />
          ) : (
            <RotateCwIcon data-icon="inline-start" />
          )}
          Save and regenerate
        </Button>
        {dialog}
      </CardContent>
    </Card>
  )
}
