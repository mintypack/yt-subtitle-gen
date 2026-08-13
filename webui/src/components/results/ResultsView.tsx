import { useState } from 'react'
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

function defaultTracks(tracks: Track[]): string[] {
  const generated = tracks.filter((track) => track.kind === 'generated')
  return (generated.length > 0 ? generated : tracks).slice(0, 2).map((track) => track.id)
}

export function ResultsView({ job }: { job: Job }) {
  const [enabled, setEnabled] = useState(() => defaultTracks(job.tracks))
  const [query, setQuery] = useState('')
  const [diff, setDiff] = useState(false)
  const [editMode, setEditMode] = useState(false)
  const [editing, setEditing] = useState<{ cue: Cue; track: Track } | null>(null)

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

        <Button
          variant={editMode ? 'default' : 'outline'}
          onClick={() => setEditMode(!editMode)}
          aria-pressed={editMode}
        >
          <PencilIcon data-icon="inline-start" />
          Edit cues
        </Button>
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
          <div className="grid gap-x-4 pr-3" style={gridTemplate}>
            {visible.map((cue) => (
              <div key={cue.index} className="contents">
                <div
                  className="col-span-full mt-3 flex items-center gap-2 first:mt-0"
                  style={{ gridColumn: '1 / -1' }}
                >
                  <span className="rounded-full bg-muted px-2 py-0.5 font-mono text-xs text-muted-foreground">
                    {formatCueRange(cue.start_ms, cue.end_ms)}
                  </span>
                  <span className="h-px flex-1 bg-border" />
                </div>
                {columns.map((track) => {
                  const pairId = pairs[track.id]
                  const content = (
                    <CueText
                      text={cue.text[track.id]}
                      pair={pairId ? cue.text[pairId] : undefined}
                      query={query}
                      diff={diff}
                    />
                  )
                  return editMode ? (
                    <button
                      key={track.id}
                      type="button"
                      onClick={() => setEditing({ cue, track })}
                      className="rounded-md border-l-2 border-primary/40 px-2 py-1.5 text-left text-sm leading-relaxed hover:bg-muted"
                    >
                      {content}
                    </button>
                  ) : (
                    <div
                      key={track.id}
                      className="border-l-2 border-border px-2 py-1.5 text-sm leading-relaxed"
                    >
                      {content}
                    </div>
                  )
                })}
              </div>
            ))}
          </div>
        </ScrollArea>
      </Card>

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
}
