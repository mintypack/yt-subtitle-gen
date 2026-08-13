import { useNavigate } from 'react-router'
import { HistoryIcon } from 'lucide-react'
import type { CachedJob } from '@/api/types'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { languageName } from '@/lib/lang'
import { formatRelative } from '@/lib/time'

interface Props {
  cached: CachedJob
  onRegenerate: () => void
  regenerating: boolean
}

export function SeenBeforeBanner({ cached, onRegenerate, regenerating }: Props) {
  const navigate = useNavigate()

  return (
    <Alert>
      <HistoryIcon />
      <AlertTitle>You have subtitled this video before.</AlertTitle>
      <AlertDescription>
        A {languageName(cached.target_lang)} result from {formatRelative(cached.created_at)} is
        cached, so there is no need to re-run it.
      </AlertDescription>
      <div className="col-start-2 mt-2 flex flex-wrap gap-2">
        <Button size="sm" onClick={() => navigate(`/job/${cached.job_id}`)}>
          View previous result
        </Button>
        <Button size="sm" variant="outline" onClick={onRegenerate} disabled={regenerating}>
          Regenerate
        </Button>
      </div>
    </Alert>
  )
}
