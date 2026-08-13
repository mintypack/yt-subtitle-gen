import { SparklesIcon } from 'lucide-react'
import type { Track } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { languageBadge } from '@/lib/lang'

interface Props {
  tracks: Track[]
  enabled: string[]
  onChange: (ids: string[]) => void
  diff: boolean
  onDiffChange: (on: boolean) => void
  diffAvailable: boolean
}

export function TrackPicker({
  tracks,
  enabled,
  onChange,
  diff,
  onDiffChange,
  diffAvailable,
}: Props) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-sm text-muted-foreground">Compare tracks:</span>
      <ToggleGroup
        type="multiple"
        variant="outline"
        value={enabled}
        // At least one column has to stay on or the grid has nothing to render.
        onValueChange={(value: string[]) => value.length > 0 && onChange(value)}
      >
        {tracks.map((track) => (
          <ToggleGroupItem key={track.id} value={track.id} className="gap-2">
            {languageBadge(track.lang)} · {track.label}
            <Badge variant={track.kind === 'generated' ? 'default' : 'secondary'}>
              {track.kind}
            </Badge>
          </ToggleGroupItem>
        ))}
      </ToggleGroup>

      {diffAvailable ? (
        <>
          <Separator orientation="vertical" className="h-6" />
          <Button
            variant={diff ? 'default' : 'outline'}
            size="sm"
            onClick={() => onDiffChange(!diff)}
            aria-pressed={diff}
          >
            <SparklesIcon data-icon="inline-start" />
            Highlight differences
          </Button>
        </>
      ) : null}
    </div>
  )
}
