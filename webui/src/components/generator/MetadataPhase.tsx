import { useState } from 'react'
import { ArrowRightIcon, SparklesIcon } from 'lucide-react'
import type {
  JobCreate,
  Settings,
  TranscribeMode,
  TranslateMode,
  VideoMetadata,
} from '@/api/types'
import { Button } from '@/components/ui/button'
import { Field, FieldDescription, FieldLabel } from '@/components/ui/field'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Spinner } from '@/components/ui/spinner'
import { Textarea } from '@/components/ui/textarea'
import { useLanguages } from '@/hooks/useSettings'
import { defaultCaptionLang } from '@/lib/captions'
import { languageName } from '@/lib/lang'
import { PlanPicker } from './PlanPicker'
import { TrackInventory } from './TrackInventory'

interface Props {
  video: VideoMetadata
  settings: Settings | undefined
  onSubmit: (payload: Omit<JobCreate, 'url'>) => void
  submitting: boolean
}

/**
 * Owns the create-job payload. Keyed by video id from the parent, so pasting a
 * different URL re-initialises every default instead of leaking the old choices.
 */
export function MetadataPhase({ video, settings, onSubmit, submitting }: Props) {
  const { data: languages } = useLanguages()

  const original = video.audio_streams.find((stream) => stream.original) ?? video.audio_streams[0]
  const [audioStreamId, setAudioStreamId] = useState<string | null>(original?.id ?? null)
  const [langOverride, setLangOverride] = useState<string | null>(null)
  const [targetLang, setTargetLang] = useState(settings?.defaults.target_lang ?? 'en')
  const [contextNotes, setContextNotes] = useState('')

  // The picked audio track is what Whisper will hear, so its language is a better
  // default than the video's own tag, which describes the original upload. Derived
  // rather than stored so switching tracks moves it; an explicit pick still wins.
  const streamLang = video.audio_streams.find((stream) => stream.id === audioStreamId)?.lang
  const detectedLang =
    streamLang && streamLang !== 'und' ? streamLang : (video.detected_source_lang ?? 'auto')
  const sourceLang = langOverride ?? detectedLang

  // The caption used as the transcript can be in any published language, not
  // only the audio's, so it is chosen separately and only used in that mode.
  const [captionPick, setCaptionPick] = useState<string | null>(null)
  const captionLang = captionPick ?? defaultCaptionLang(video.caption_tracks, sourceLang)

  const preference = settings?.defaults.on_existing_captions ?? 'ask'
  const captionFor = (lang: string) => video.caption_tracks.find((track) => track.lang === lang)
  const preferExisting = (lang: string) =>
    preference === 'use_existing' && Boolean(captionFor(lang))

  const [transcribeMode, setTranscribeMode] = useState<TranscribeMode>(
    preferExisting(sourceLang) ? 'existing' : 'whisper',
  )
  const [translateMode, setTranslateMode] = useState<TranslateMode>(
    preferExisting(targetLang) ? 'existing' : 'llm',
  )

  // Switching the target language can invalidate a "use existing" choice.
  const effectiveTranslateMode: TranslateMode =
    translateMode === 'existing' && !captionFor(targetLang) ? 'llm' : translateMode
  const effectiveTranscribeMode: TranscribeMode =
    transcribeMode === 'existing' && !captionLang ? 'whisper' : transcribeMode
  const transcriptLang =
    effectiveTranscribeMode === 'existing' && captionLang ? captionLang : sourceLang

  const nothingToGenerate =
    effectiveTranscribeMode === 'existing' && effectiveTranslateMode === 'existing'

  // A transcript-only run has no target, so the target language is neither
  // asked for nor allowed to block submission.
  const transcribeOnly = effectiveTranslateMode === 'none'
  const sameLanguage = !transcribeOnly && transcriptLang === targetLang

  const transcriptClause =
    effectiveTranscribeMode === 'whisper'
      ? `Transcribe the ${languageName(sourceLang)} audio with Whisper`
      : `Reuse the published ${languageName(transcriptLang)} caption`

  const summary = transcribeOnly
    ? `${transcriptClause}, without translating`
    : [
        transcriptClause,
        effectiveTranslateMode === 'llm'
          ? `translate to ${languageName(targetLang)} with an LLM`
          : `reuse the published ${languageName(targetLang)} caption`,
      ].join(', then ')

  const options = languages ?? []

  return (
    <div className="flex flex-col gap-6">
      <TrackInventory
        audioStreams={video.audio_streams}
        captionTracks={video.caption_tracks}
        selectedStreamId={audioStreamId}
        onSelectStream={setAudioStreamId}
      />

      <div className="flex flex-wrap items-start gap-4">
        <Field className="w-52">
          <FieldLabel htmlFor="source-lang">Original language</FieldLabel>
          <Select value={sourceLang} onValueChange={setLangOverride}>
            <SelectTrigger id="source-lang">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="auto">Auto-detect</SelectItem>
                {options.map((language) => (
                  <SelectItem key={language.code} value={language.code}>
                    {language.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
          <FieldDescription>Taken from the selected audio track. Override if wrong.</FieldDescription>
        </Field>

        <ArrowRightIcon className="mt-8 size-5 text-muted-foreground" />

        <Field className="w-52">
          <FieldLabel htmlFor="target-lang">Translate to</FieldLabel>
          <Select value={targetLang} onValueChange={setTargetLang} disabled={transcribeOnly}>
            <SelectTrigger id="target-lang">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {options.map((language) => (
                  <SelectItem key={language.code} value={language.code}>
                    {language.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
          <FieldDescription>
            {transcribeOnly ? 'Not used, translation is skipped' : 'Target language'}
          </FieldDescription>
        </Field>
      </div>

      <PlanPicker
        sourceLang={sourceLang}
        targetLang={targetLang}
        captionTracks={video.caption_tracks}
        captionLang={captionLang}
        onCaptionLang={setCaptionPick}
        transcribeMode={effectiveTranscribeMode}
        translateMode={effectiveTranslateMode}
        onTranscribeMode={setTranscribeMode}
        onTranslateMode={setTranslateMode}
      />

      {effectiveTranslateMode === 'llm' ? (
        <Field>
          <FieldLabel htmlFor="context-notes">Context notes</FieldLabel>
          <Textarea
            id="context-notes"
            rows={3}
            placeholder="Names, game or show terms, who is speaking. Optional."
            value={contextNotes}
            onChange={(event) => setContextNotes(event.target.value)}
          />
          <FieldDescription>
            Sent to the translator with the title and description, to get names and terms right.
          </FieldDescription>
        </Field>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-dashed border-border px-4 py-3">
        <p className="text-sm">{summary}.</p>
        <Button
          size="lg"
          disabled={submitting || sameLanguage}
          onClick={() =>
            onSubmit({
              audio_stream_id: audioStreamId,
              source_lang: transcriptLang,
              // target_lang is not nullable, so a transcript-only job stores
              // its own source language rather than a target it never produces.
              target_lang: transcribeOnly ? transcriptLang : targetLang,
              transcribe_mode: effectiveTranscribeMode,
              translate_mode: effectiveTranslateMode,
              context_notes: contextNotes.trim() || null,
            })
          }
        >
          {submitting ? <Spinner data-icon="inline-start" /> : <SparklesIcon data-icon="inline-start" />}
          {nothingToGenerate ? 'Load subtitles' : 'Generate'}
        </Button>
      </div>

      {sameLanguage ? (
        <p className="text-sm text-destructive">
          Pick a target language different from the original.
        </p>
      ) : null}
    </div>
  )
}
