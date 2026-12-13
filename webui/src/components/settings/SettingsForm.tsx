import { useState } from 'react'
import { toast } from 'sonner'
import type { ReasoningEffort, Settings, SettingsInput, VideoHeight } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Separator } from '@/components/ui/separator'
import { Slider } from '@/components/ui/slider'
import { Spinner } from '@/components/ui/spinner'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import {
  useBuiltinInstructions,
  useLanguages,
  useModels,
  useSaveSettings,
  useTestConnection,
} from '@/hooks/useSettings'
import { effortForModel, effortOptions } from '@/lib/effort'

const WHISPER_MODELS = ['tiny', 'base', 'small', 'medium', 'large-v2', 'large-v3', 'large-v3-turbo']
const COMPUTE_TYPES = ['float16', 'int8_float16', 'int8', 'float32']
const VIDEO_HEIGHTS: VideoHeight[] = [360, 480, 720, 1080]
const EFFORT_LABELS: Record<ReasoningEffort, string> = {
  default: 'Model default',
  none: 'None',
  minimal: 'Minimal',
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  xhigh: 'Extra high',
}

/** The api key is write-only, so the draft tracks it separately from the loaded doc. */
function toDraft(settings: Settings): SettingsInput {
  return {
    llm: { provider: settings.llm.provider, base_url: settings.llm.base_url },
    transcription: { ...settings.transcription },
    translation: { ...settings.translation },
    media: { ...settings.media },
    defaults: { ...settings.defaults },
  }
}

export function SettingsForm({ settings }: { settings: Settings }) {
  const [draft, setDraft] = useState<SettingsInput>(() => toDraft(settings))
  const [apiKey, setApiKey] = useState('')

  const save = useSaveSettings()
  const test = useTestConnection()
  const { data: models } = useModels()
  const { data: languages } = useLanguages()
  const { data: builtin } = useBuiltinInstructions()
  const efforts = effortOptions(models?.find((model) => model.id === draft.translation.model))

  const modelOptions = models ?? []
  const patch = <K extends keyof SettingsInput>(section: K, values: Partial<SettingsInput[K]>) =>
    setDraft((current) => ({ ...current, [section]: { ...current[section], ...values } }))

  const submit = () => {
    save.mutate(
      { ...draft, llm: { ...draft.llm, api_key: apiKey || undefined } },
      {
        onSuccess: () => {
          setApiKey('')
          toast.success('Settings saved')
        },
        onError: (error) => toast.error(error.message),
      },
    )
  }

  /** A model picker that still shows the stored value when the catalogue is empty. */
  const modelSelect = (value: string, onChange: (next: string) => void, id: string) => (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {(modelOptions.some((model) => model.id === value)
            ? modelOptions
            : [{ id: value, name: value }, ...modelOptions]
          ).map((model) => (
            <SelectItem key={model.id} value={model.id}>
              {model.name ?? model.id}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>LLM provider</CardTitle>
          <CardDescription>
            An OpenAI-compatible endpoint used for translation and review. Point the base URL
            anywhere that speaks the chat completions shape.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field orientation="horizontal">
              <FieldLabel htmlFor="provider">Provider</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                value={draft.llm.provider}
                onValueChange={(value) =>
                  value &&
                  patch('llm', {
                    provider: value as 'openrouter' | 'ollama',
                    base_url:
                      value === 'ollama'
                        ? 'http://localhost:11434/v1'
                        : 'https://openrouter.ai/api/v1',
                  })
                }
              >
                <ToggleGroupItem value="openrouter">OpenRouter</ToggleGroupItem>
                <ToggleGroupItem value="ollama">Ollama (local)</ToggleGroupItem>
              </ToggleGroup>
            </Field>

            <Field>
              <FieldLabel htmlFor="base-url">Base URL</FieldLabel>
              <Input
                id="base-url"
                value={draft.llm.base_url}
                onChange={(event) => patch('llm', { base_url: event.target.value })}
              />
            </Field>

            <Field>
              <FieldLabel htmlFor="api-key">API key</FieldLabel>
              <Input
                id="api-key"
                type="password"
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
                placeholder={settings.llm.has_api_key ? 'Saved. Type to replace.' : 'Not set'}
                disabled={draft.llm.provider === 'ollama'}
              />
              <FieldDescription>
                Stored on this machine and never sent back to the browser. Not needed for Ollama.
              </FieldDescription>
            </Field>

            <Field orientation="horizontal">
              <FieldLabel>Connection</FieldLabel>
              <div className="flex items-center gap-2">
                {test.data ? (
                  <Badge variant={test.data.ok ? 'success' : 'destructive'}>
                    {test.data.ok ? 'Connected' : (test.data.message ?? 'Failed')}
                  </Badge>
                ) : (
                  <Badge variant="outline">Not tested</Badge>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => test.mutate()}
                  disabled={test.isPending}
                >
                  {test.isPending ? <Spinner data-icon="inline-start" /> : null}
                  Test connection
                </Button>
              </div>
            </Field>
            <FieldDescription>Tests the saved settings, not unsaved edits.</FieldDescription>
          </FieldGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Transcription</CardTitle>
          <CardDescription>Runs locally with WhisperX.</CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="whisper-model">Whisper model</FieldLabel>
              <Select
                value={draft.transcription.model}
                onValueChange={(value) => patch('transcription', { model: value })}
              >
                <SelectTrigger id="whisper-model">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {WHISPER_MODELS.map((model) => (
                      <SelectItem key={model} value={model}>
                        {model}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
              <FieldDescription>Larger is more accurate and slower.</FieldDescription>
            </Field>

            <Field orientation="horizontal">
              <FieldLabel htmlFor="device">Device</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                value={draft.transcription.device}
                onValueChange={(value) => value && patch('transcription', { device: value })}
              >
                <ToggleGroupItem value="cpu">CPU</ToggleGroupItem>
                <ToggleGroupItem value="cuda">CUDA (GPU)</ToggleGroupItem>
              </ToggleGroup>
            </Field>

            <Field>
              <FieldLabel htmlFor="compute-type">Compute type</FieldLabel>
              <Select
                value={draft.transcription.compute_type}
                onValueChange={(value) => patch('transcription', { compute_type: value })}
              >
                <SelectTrigger id="compute-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {COMPUTE_TYPES.map((type) => (
                      <SelectItem key={type} value={type}>
                        {type}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>

            <Field orientation="horizontal">
              <FieldLabel htmlFor="word-alignment">Word-level alignment</FieldLabel>
              <Switch
                id="word-alignment"
                checked={draft.transcription.word_alignment}
                onCheckedChange={(checked) => patch('transcription', { word_alignment: checked })}
              />
            </Field>

            <Field orientation="horizontal">
              <FieldLabel htmlFor="diarize">Speaker diarization</FieldLabel>
              <Switch
                id="diarize"
                checked={draft.transcription.diarize}
                onCheckedChange={(checked) => patch('transcription', { diarize: checked })}
              />
            </Field>

            <Field orientation="horizontal">
              <FieldLabel htmlFor="isolate-vocals">Isolate vocals first</FieldLabel>
              <Switch
                id="isolate-vocals"
                checked={draft.transcription.isolate_vocals}
                onCheckedChange={(checked) => patch('transcription', { isolate_vocals: checked })}
              />
            </Field>
            <FieldDescription>
              Runs Inworld voice isolation before Whisper and keeps the cleaned audio for the
              player. Slower; best for music-heavy videos.
            </FieldDescription>
          </FieldGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Review player</CardTitle>
          <CardDescription>Media for playing a job back alongside its subtitles.</CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field orientation="horizontal">
              <FieldLabel htmlFor="download-video">Download video</FieldLabel>
              <Switch
                id="download-video"
                checked={draft.media.download_video}
                onCheckedChange={(checked) => patch('media', { download_video: checked })}
              />
            </Field>
            <FieldDescription>
              Fetched after each job and with Fetch media. It plays muted under the chosen audio.
            </FieldDescription>

            <Field>
              <FieldLabel htmlFor="max-height">Maximum resolution</FieldLabel>
              <Select
                value={String(draft.media.max_height)}
                onValueChange={(value) =>
                  patch('media', { max_height: Number(value) as VideoHeight })
                }
                disabled={!draft.media.download_video}
              >
                <SelectTrigger id="max-height">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {VIDEO_HEIGHTS.map((height) => (
                      <SelectItem key={height} value={String(height)}>
                        {height}p
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          </FieldGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Translation</CardTitle>
          <CardDescription>Uses the LLM provider configured above.</CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="translation-model">Translation model</FieldLabel>
              {modelSelect(
                draft.translation.model,
                (value) =>
                  patch('translation', {
                    model: value,
                    reasoning_effort: effortForModel(
                      draft.translation.reasoning_effort,
                      models?.find((model) => model.id === value),
                    ),
                  }),
                'translation-model',
              )}
            </Field>

            <Separator />

            <Field orientation="horizontal">
              <FieldLabel htmlFor="fix-misheard">Fix misheard words in the transcript</FieldLabel>
              <Switch
                id="fix-misheard"
                checked={draft.translation.fix_misheard}
                onCheckedChange={(checked) => patch('translation', { fix_misheard: checked })}
              />
            </Field>
            <FieldDescription>
              While translating, the model may also correct words Whisper misheard. Small fixes
              only; the original Whisper text is kept as its own track. Applies to Whisper
              transcripts translated by the LLM.
            </FieldDescription>

            <Separator />

            <Field orientation="horizontal">
              <FieldLabel htmlFor="set-temperature">Set temperature manually</FieldLabel>
              <Switch
                id="set-temperature"
                checked={draft.translation.set_temperature}
                onCheckedChange={(checked) => patch('translation', { set_temperature: checked })}
              />
            </Field>
            {draft.translation.set_temperature ? (
              <Field>
                <FieldLabel htmlFor="temperature">
                  Temperature: {draft.translation.temperature.toFixed(1)}
                </FieldLabel>
                <Slider
                  id="temperature"
                  min={0}
                  max={1}
                  step={0.1}
                  value={[draft.translation.temperature]}
                  onValueChange={([value]) => patch('translation', { temperature: value })}
                  className="max-w-sm"
                />
                <FieldDescription>Lower is more literal and consistent.</FieldDescription>
              </Field>
            ) : (
              <FieldDescription>Off uses the model's own default. Some reasoning models ignore temperature.</FieldDescription>
            )}

            <Field>
              <FieldLabel htmlFor="reasoning-effort">Reasoning effort</FieldLabel>
              <Select
                value={draft.translation.reasoning_effort}
                onValueChange={(value) =>
                  patch('translation', { reasoning_effort: value as ReasoningEffort })
                }
              >
                <SelectTrigger id="reasoning-effort" className="max-w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {efforts.map((effort) => (
                      <SelectItem key={effort} value={effort}>
                        {EFFORT_LABELS[effort]}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
              <FieldDescription>
                Only the levels this model supports are listed. Higher effort is slower and costs
                more.
              </FieldDescription>
            </Field>

            <Separator />

            <Field orientation="horizontal">
              <FieldLabel htmlFor="custom-instructions-on">Custom translation instructions</FieldLabel>
              <Switch
                id="custom-instructions-on"
                checked={draft.translation.custom_instructions_on}
                onCheckedChange={(checked) =>
                  patch('translation', {
                    custom_instructions_on: checked,
                    custom_instructions:
                      checked && !draft.translation.custom_instructions.trim()
                        ? (builtin ?? '')
                        : draft.translation.custom_instructions,
                  })
                }
              />
            </Field>
            {draft.translation.custom_instructions_on ? (
              <Field>
                <Textarea
                  id="custom-instructions"
                  aria-label="Custom translation instructions"
                  rows={6}
                  value={draft.translation.custom_instructions}
                  onChange={(event) =>
                    patch('translation', { custom_instructions: event.target.value })
                  }
                />
                <FieldDescription>
                  Style only. The languages, line rules and answer format are always added by the
                  app.
                </FieldDescription>
                <Button
                  variant="outline"
                  size="sm"
                  className="w-fit self-start"
                  disabled={!builtin}
                  onClick={() => patch('translation', { custom_instructions: builtin ?? '' })}
                >
                  Reset to built-in
                </Button>
              </Field>
            ) : (
              <FieldDescription>Off uses the built-in instructions.</FieldDescription>
            )}
          </FieldGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Defaults</CardTitle>
          <CardDescription>Pre-filled on the generator for every new job.</CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="default-lang">Default target language</FieldLabel>
              <Select
                value={draft.defaults.target_lang}
                onValueChange={(value) => patch('defaults', { target_lang: value })}
              >
                <SelectTrigger id="default-lang" className="max-w-60">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {(languages ?? []).map((language) => (
                      <SelectItem key={language.code} value={language.code}>
                        {language.name}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>

            <Field orientation="horizontal">
              <FieldLabel>When captions already exist</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                value={draft.defaults.on_existing_captions}
                onValueChange={(value) =>
                  value &&
                  patch('defaults', {
                    on_existing_captions: value as 'ask' | 'always_generate' | 'use_existing',
                  })
                }
              >
                <ToggleGroupItem value="ask">Ask each time</ToggleGroupItem>
                <ToggleGroupItem value="always_generate">Always generate</ToggleGroupItem>
                <ToggleGroupItem value="use_existing">Use existing</ToggleGroupItem>
              </ToggleGroup>
            </Field>

            <Field orientation="horizontal">
              <FieldLabel>Output format</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                value={draft.defaults.output_format}
                onValueChange={(value) =>
                  value && patch('defaults', { output_format: value as 'srt' | 'vtt' | 'txt' })
                }
              >
                <ToggleGroupItem value="srt">SRT</ToggleGroupItem>
                <ToggleGroupItem value="vtt">VTT</ToggleGroupItem>
                <ToggleGroupItem value="txt">TXT</ToggleGroupItem>
              </ToggleGroup>
            </Field>

            <Field>
              <FieldLabel htmlFor="save-folder">Save folder</FieldLabel>
              <Input
                id="save-folder"
                value={draft.defaults.save_folder}
                onChange={(event) => patch('defaults', { save_folder: event.target.value })}
              />
            </Field>
          </FieldGroup>
        </CardContent>
      </Card>

      <div className="flex justify-end gap-2">
        <Button
          variant="outline"
          onClick={() => {
            setDraft(toDraft(settings))
            setApiKey('')
          }}
        >
          Reset
        </Button>
        <Button onClick={submit} disabled={save.isPending}>
          {save.isPending ? <Spinner data-icon="inline-start" /> : null}
          Save changes
        </Button>
      </div>
    </div>
  )
}
