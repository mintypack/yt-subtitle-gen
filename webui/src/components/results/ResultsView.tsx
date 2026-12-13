import { memo, useEffect, useRef, useState } from 'react'
import { ChevronDownIcon, CopyIcon, PencilIcon, SearchIcon } from 'lucide-react'
import { toast } from 'sonner'
import type { Cue, Job, Track } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from '@/components/ui/empty'
import { InputGroup, InputGroupAddon, InputGroupInput } from '@/components/ui/input-group'
import { ScrollArea } from '@/components/ui/scroll-area'
import { useEditCue } from '@/hooks/useJobs'
import { languageBadge } from '@/lib/lang'
import { defaultTracks } from '@/lib/player'
import { filterCues } from '@/lib/search'
import { formatCueRange } from '@/lib/time'
import { cn } from '@/lib/utils'
import { CueEditor } from './CueEditor'
import { CueText } from './CueText'
import { DownloadMenu } from './DownloadMenu'
import { TrackPicker } from './TrackPicker'

/** For each track, the same-language track of the other kind, if there is one. */
function pairings(tracks: Track[]): Record<string, string> {
  const pairs: Record<string, string> = {}
  for (const track of tracks) {
    const counterpart = tracks.find((t) => t.lang === track.lang && t.kind !== track.kind)
    if (counterpart) pairs[track.id] = counterpart.id
  }
  return pairs
}

/** Scroll a row into its scroll area only, leaving the page where it is. */
function revealInList(row: HTMLElement) {
  const viewport = row.closest<HTMLElement>('[data-slot="scroll-area-viewport"]')
  if (!viewport) return
  const r = row.getBoundingClientRect()
  const v = viewport.getBoundingClientRect()
  if (r.top < v.top) viewport.scrollTop += r.top - v.top
  else if (r.bottom > v.bottom) viewport.scrollTop += r.bottom - v.bottom
}

interface Props {
  job: Job
  /** The cue playing or picked, by cue index. */
  activeIndex: number | null
  onSelect: (index: number) => void
}

export const ResultsView = memo(function ResultsView({ job, activeIndex, onSelect }: Props) {
  const [enabled, setEnabled] = useState(() => defaultTracks(job.tracks))
  const [query, setQuery] = useState('')
  const [diff, setDiff] = useState(false)
  const [editing, setEditing] = useState<{ cue: Cue; track: Track } | null>(null)
  const rows = useRef(new Map<number, HTMLDivElement>())

  useEffect(() => {
    const row = activeIndex === null ? undefined : rows.current.get(activeIndex)
    if (row) revealInList(row)
  }, [activeIndex])

  const editCue = useEditCue(job.id)
  const pairs = pairings(job.tracks)
  const columns = job.tracks.filter((track) => enabled.includes(track.id))
  const visible = filterCues(job.cues, query)
  const gridTemplate = { gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }

  // Diff only means something when two shown columns share a language.
  const diffAvailable = columns.some((track) =>
    columns.some((other) => other.id !== track.id && other.lang === track.lang),
  )

  const copyTrack = async (track: Track) => {
    const text = visible.map((cue) => cue.text[track.id] ?? '').join('\n')
    await navigator.clipboard.writeText(text)
    toast.success(`Copied ${track.label} ${languageBadge(track.lang)}`)
  }

  if (job.cues.length === 0) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyTitle>No cues</EmptyTitle>
          <EmptyDescription>This job finished without producing any subtitles.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <InputGroup className="min-w-60 flex-1">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search subtitles"
            aria-label="Search subtitles"
          />
        </InputGroup>

        <DownloadMenu jobId={job.id} tracks={job.tracks} />

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline">
              <CopyIcon data-icon="inline-start" />
              Copy
              <ChevronDownIcon data-icon="inline-end" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuGroup>
              {job.tracks.map((track) => (
                <DropdownMenuItem key={track.id} onSelect={() => copyTrack(track)}>
                  {languageBadge(track.lang)} · {track.label}
                </DropdownMenuItem>
              ))}
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <TrackPicker
        tracks={job.tracks}
        enabled={enabled}
        onChange={setEnabled}
        diff={diff}
        onDiffChange={setDiff}
        diffAvailable={diffAvailable}
      />

      {query ? (
        <p className={cn('text-sm', visible.length === 0 ? 'text-destructive' : 'text-muted-foreground')}>
          {visible.length === 0
            ? `No cues match "${query}"`
            : `Showing ${visible.length} of ${job.cues.length} cues matching "${query}"`}
        </p>
      ) : null}

      <Card className="p-4">
        <div className="mb-2 grid gap-4" style={gridTemplate}>
          {columns.map((track) => (
            <div key={track.id} className="flex items-center gap-2 text-sm font-medium">
              <Badge variant="outline">{languageBadge(track.lang)}</Badge>
              {track.label}
              <Badge variant={track.kind === 'generated' ? 'default' : 'secondary'}>
                {track.kind}
              </Badge>
            </div>
          ))}
        </div>

        <ScrollArea className="h-[32rem]">
          <div className="flex flex-col gap-1 pr-3">
            {visible.map((cue) => {
              const active = cue.index === activeIndex
              return (
                <div
                  key={cue.index}
                  ref={(node) => {
                    if (node) rows.current.set(cue.index, node)
                    else rows.current.delete(cue.index)
                  }}
                  aria-current={active ? 'true' : undefined}
                  onClick={() => onSelect(cue.index)}
                  className={cn(
                    'flex cursor-pointer flex-col gap-1 rounded-md p-2 hover:bg-muted/60',
                    active && 'bg-muted hover:bg-muted',
                  )}
                >
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation()
                        onSelect(cue.index)
                      }}
                      aria-label={`Jump to ${formatCueRange(cue.start_ms, cue.end_ms)}`}
                      className="rounded-full bg-background px-2 py-0.5 font-mono text-xs text-muted-foreground"
                    >
                      {formatCueRange(cue.start_ms, cue.end_ms)}
                    </button>
                    <span className="h-px flex-1 bg-border" />
                    {active ? (
                      <EditButton
                        columns={columns}
                        onEdit={(track) => setEditing({ cue, track })}
                      />
                    ) : null}
                  </div>
                  <div className="grid gap-x-4" style={gridTemplate}>
                    {columns.map((track) => {
                      const pairId = pairs[track.id]
                      return (
                        <div
                          key={track.id}
                          className="border-l-2 border-border px-2 py-1.5 text-sm leading-relaxed"
                        >
                          <CueText
                            text={cue.text[track.id]}
                            pair={pairId ? cue.text[pairId] : undefined}
                            query={query}
                            diff={diff}
                          />
                        </div>
                      )
                    })}
                  </div>
                </div>
              )
            })}
          </div>
        </ScrollArea>
      </Card>
      <p className="text-xs text-muted-foreground">
        Click a line to jump there. The list follows playback.
      </p>

      {editing ? (
        <CueEditor
          cue={editing.cue}
          track={editing.track}
          saving={editCue.isPending}
          onClose={() => setEditing(null)}
          onSave={(text) => {
            editCue.mutate(
              { index: editing.cue.index, track: editing.track.id, text },
              {
                onSuccess: () => setEditing(null),
                onError: (error) => toast.error(error.message),
              },
            )
          }}
        />
      ) : null}
    </div>
  )
})

/** Edit the active line: straight to the editor for one column, a menu for several. */
function EditButton({ columns, onEdit }: { columns: Track[]; onEdit: (track: Track) => void }) {
  if (columns.length === 1) {
    return (
      <Button
        size="sm"
        variant="outline"
        onClick={(event) => {
          event.stopPropagation()
          onEdit(columns[0])
        }}
      >
        <PencilIcon data-icon="inline-start" />
        Edit
      </Button>
    )
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild onClick={(event) => event.stopPropagation()}>
        <Button size="sm" variant="outline">
          <PencilIcon data-icon="inline-start" />
          Edit
          <ChevronDownIcon data-icon="inline-end" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" onClick={(event) => event.stopPropagation()}>
        <DropdownMenuGroup>
          {columns.map((track) => (
            <DropdownMenuItem key={track.id} onSelect={() => onEdit(track)}>
              Edit {track.label} {languageBadge(track.lang)}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
