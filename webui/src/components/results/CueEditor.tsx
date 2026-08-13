import { useState } from 'react'
import type { Cue, Track } from '@/api/types'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { languageBadge } from '@/lib/lang'
import { formatCueRange } from '@/lib/time'

interface Props {
  cue: Cue
  track: Track
  onSave: (text: string) => void
  onClose: () => void
  saving: boolean
}

export function CueEditor({ cue, track, onSave, onClose, saving }: Props) {
  const [text, setText] = useState(cue.text[track.id] ?? '')

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            Edit cue {cue.index} · {languageBadge(track.lang)} {track.label}
          </DialogTitle>
          <DialogDescription>{formatCueRange(cue.start_ms, cue.end_ms)}</DialogDescription>
        </DialogHeader>
        <Textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          rows={4}
          autoFocus
        />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => onSave(text)} disabled={saving || text === cue.text[track.id]}>
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
