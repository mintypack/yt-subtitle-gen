import { CircleAlertIcon, CircleCheckIcon } from 'lucide-react'
import type { CaptionTrack, TranscribeMode, TranslateMode } from '@/api/types'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldLabel } from '@/components/ui/field'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { languageName } from '@/lib/lang'
import { cn } from '@/lib/utils'

const ITEM =
  'h-auto flex-1 flex-col items-start justify-start gap-0.5 px-3 py-2.5 text-left whitespace-normal'
const SELECTED = 'data-[state=on]:border-primary data-[state=on]:bg-primary/10'

interface Props {
  sourceLang: string
  targetLang: string
  captionTracks: CaptionTrack[]
  captionLang: string | null
  onCaptionLang: (lang: string) => void
  transcribeMode: TranscribeMode
  translateMode: TranslateMode
  onTranscribeMode: (mode: TranscribeMode) => void
  onTranslateMode: (mode: TranslateMode) => void
}

/** Whether YouTube already publishes a caption in this language, and how good it is. */
function captionFor(tracks: CaptionTrack[], lang: string): CaptionTrack | undefined {
  return tracks.find((track) => track.lang === lang) ?? tracks.find((t) => t.lang.startsWith(lang))
}

function FoundLine({ caption, lang }: { caption: CaptionTrack | undefined; lang: string }) {
  if (!caption) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <CircleAlertIcon className="size-4 text-warning" />
        No {languageName(lang)} caption on YouTube
      </p>
    )
  }
  return (
    <p className="flex items-center gap-2 text-sm text-muted-foreground">
      {caption.kind === 'manual' ? (
        <CircleCheckIcon className="size-4 text-success" />
      ) : (
        <CircleAlertIcon className="size-4 text-warning" />
      )}
      {caption.kind === 'manual' ? 'Manual' : 'Only auto-translated'} {languageName(lang)} caption
      on YouTube
    </p>
  )
}

export function PlanPicker({
  sourceLang,
  targetLang,
  captionTracks,
  captionLang,
  onCaptionLang,
  transcribeMode,
  translateMode,
  onTranscribeMode,
  onTranslateMode,
}: Props) {
  const sourceCaption = captionFor(captionTracks, sourceLang)
  const targetCaption = captionFor(captionTracks, targetLang)
  const skipping = translateMode === 'none'

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>1 &middot; Transcript</CardTitle>
          <CardDescription>Original audio &middot; {languageName(sourceLang)}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {transcribeMode === 'whisper' && sourceLang !== 'auto' ? (
            <FoundLine caption={sourceCaption} lang={sourceLang} />
          ) : null}
          <ToggleGroup
            type="single"
            variant="outline"
            value={transcribeMode}
            onValueChange={(value) => value && onTranscribeMode(value as TranscribeMode)}
            className="w-full items-stretch"
          >
            <ToggleGroupItem value="whisper" className={cn(ITEM, SELECTED)}>
              <span className="font-medium">Transcribe with Whisper</span>
              <span className="text-xs text-muted-foreground">
                most accurate timing and punctuation
              </span>
            </ToggleGroupItem>
            <ToggleGroupItem
              value="existing"
              disabled={captionTracks.length === 0}
              className={cn(ITEM, SELECTED)}
            >
              <span className="font-medium">Use YouTube caption</span>
              <span className="text-xs text-muted-foreground">
                {captionTracks.length > 0 ? 'instant, skips transcription' : 'none published'}
              </span>
            </ToggleGroupItem>
          </ToggleGroup>
          {transcribeMode === 'existing' && captionLang ? (
            <Field>
              <FieldLabel htmlFor="caption-lang">Caption</FieldLabel>
              <Select value={captionLang} onValueChange={onCaptionLang}>
                <SelectTrigger id="caption-lang">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {captionTracks.map((track) => (
                      <SelectItem key={track.lang} value={track.lang}>
                        {languageName(track.lang)} ({track.kind})
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>2 &middot; Translation</CardTitle>
          <CardDescription>
            {skipping ? 'Transcript only' : `Target · ${languageName(targetLang)}`}
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {skipping ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <CircleCheckIcon className="size-4 text-success" />
              Only the {languageName(sourceLang)} transcript will be produced
            </p>
          ) : (
            <FoundLine caption={targetCaption} lang={targetLang} />
          )}
          <ToggleGroup
            type="single"
            variant="outline"
            value={translateMode}
            onValueChange={(value) => value && onTranslateMode(value as TranslateMode)}
            className="w-full items-stretch"
          >
            <ToggleGroupItem value="llm" className={cn(ITEM, SELECTED)}>
              <span className="font-medium">Translate with an LLM</span>
              <span className="text-xs text-muted-foreground">higher quality wording</span>
            </ToggleGroupItem>
            <ToggleGroupItem
              value="existing"
              disabled={!targetCaption}
              className={cn(ITEM, SELECTED)}
            >
              <span className="font-medium">Use YouTube caption</span>
              <span className="text-xs text-muted-foreground">
                {targetCaption ? 'instant, skips translation' : 'none published'}
              </span>
            </ToggleGroupItem>
            <ToggleGroupItem value="none" className={cn(ITEM, SELECTED)}>
              <span className="font-medium">Skip translation</span>
              <span className="text-xs text-muted-foreground">transcript only, no LLM call</span>
            </ToggleGroupItem>
          </ToggleGroup>
        </CardContent>
      </Card>
    </div>
  )
}
