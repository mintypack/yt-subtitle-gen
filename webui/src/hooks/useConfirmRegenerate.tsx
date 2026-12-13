import { type ReactNode, useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

/**
 * Ask before a regenerate that would replace lines edited by hand.
 *
 * confirm(edited, run) calls run at once when nothing was edited, and otherwise
 * opens the dialog, which calls run only on "Regenerate". Render dialog once.
 */
export function useConfirmRegenerate(): {
  confirm: (edited: boolean, run: () => void) => void
  dialog: ReactNode
} {
  const [pending, setPending] = useState<(() => void) | null>(null)

  const confirm = (edited: boolean, run: () => void) => {
    if (edited) setPending(() => run)
    else run()
  }

  const dialog = (
    <Dialog open={pending !== null} onOpenChange={(open) => !open && setPending(null)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Replace your edits?</DialogTitle>
          <DialogDescription>
            This job has lines you edited by hand. Regenerating replaces them with new output.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            onClick={() => {
              pending?.()
              setPending(null)
            }}
          >
            Regenerate
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )

  return { confirm, dialog }
}
