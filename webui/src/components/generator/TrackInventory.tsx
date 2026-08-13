import type { AudioStream, CaptionTrack } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { languageName } from '@/lib/lang'

interface Props {
  audioStreams: AudioStream[]
  captionTracks: CaptionTrack[]
  selectedStreamId: string | null
  onSelectStream: (id: string) => void
}

export function TrackInventory({
  audioStreams,
  captionTracks,
  selectedStreamId,
  onSelectStream,
}: Props) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Audio stream</CardTitle>
          <CardDescription>
            Whisper transcribes the stream you pick, dubbed tracks included.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {audioStreams.length === 0 ? (
            <p className="text-sm text-muted-foreground">No selectable audio streams.</p>
          ) : (
            <RadioGroup
              value={selectedStreamId ?? undefined}
              onValueChange={onSelectStream}
              className="gap-1"
            >
              {audioStreams.map((stream) => (
                <Label
                  key={stream.id}
                  htmlFor={`audio-${stream.id}`}
                  className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 font-normal hover:bg-muted"
                >
                  <RadioGroupItem value={stream.id} id={`audio-${stream.id}`} />
                  <span className="flex-1">{languageName(stream.lang)}</span>
                  <Badge variant={stream.original ? 'default' : 'secondary'}>
                    {stream.original ? 'original' : 'dubbed'}
                  </Badge>
                </Label>
              ))}
            </RadioGroup>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Subtitles on YouTube</CardTitle>
          <CardDescription>
            Manual captions are usually more accurate than auto-translated ones.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {captionTracks.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              This video has no published captions, so both steps have to be generated.
            </p>
          ) : (
            <ul className="flex flex-col">
              {captionTracks.map((track) => (
                <li
                  key={`${track.lang}-${track.kind}`}
                  className="flex items-center gap-3 border-b border-border py-2 last:border-b-0"
                >
                  <span className="flex-1 text-sm">{languageName(track.lang)}</span>
                  <Badge variant={track.kind === 'manual' ? 'success' : 'warning'}>
                    {track.kind === 'manual' ? 'manual' : 'auto-translated'}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
