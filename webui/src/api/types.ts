/**
 * Wire types mirroring backend/app/schemas. Dates arrive as ISO strings.
 */

export type TranscribeMode = 'whisper' | 'existing'
export type TranslateMode = 'llm' | 'existing' | 'none'
export type JobStatus = 'queued' | 'running' | 'done' | 'failed' | 'canceled'
export type JobStep =
  | 'fetch'
  | 'isolate'
  | 'transcribe'
  | 'align'
  | 'translate'
  | 'build'
export type OutputFormat = 'srt' | 'vtt' | 'txt'

export interface AudioStream {
  id: string
  lang: string
  original: boolean
}

export interface CaptionTrack {
  lang: string
  kind: 'manual' | 'auto'
}

export interface CachedJob {
  job_id: string
  created_at: string
  target_lang: string
  status: JobStatus
  edited: boolean
}

export interface VideoMetadata {
  video_id: string
  url: string
  title: string
  channel: string | null
  subscribers: number | null
  views: number | null
  uploaded_at: string | null
  duration_ms: number | null
  thumbnail: string | null
  detected_source_lang: string | null
  description: string | null
  audio_streams: AudioStream[]
  caption_tracks: CaptionTrack[]
  cached_job: CachedJob | null
}

export interface JobCreate {
  url: string
  audio_stream_id?: string | null
  source_lang: string
  target_lang: string
  transcribe_mode: TranscribeMode
  translate_mode: TranslateMode
  context_notes?: string | null
}

export interface Progress {
  done: number
  total: number
  eta_ms: number | null
}

export interface JobError {
  code: string
  message: string
  detail: string | null
  step: string | null
}

export interface Track {
  id: string
  label: string
  lang: string
  /** original: the Whisper text before the model's corrections. */
  kind: 'generated' | 'existing' | 'original'
  source: string
}

export interface Cue {
  index: number
  start_ms: number
  end_ms: number
  /** Cue text keyed by track id, so any subset of tracks can be rendered. */
  text: Record<string, string>
}

/** Which player files the backend keeps for a job. */
export interface MediaState {
  audio: boolean
  video: boolean
  /** none: not made from cleaned audio; missing: it was, but the file is gone. */
  cleaned: 'none' | 'ready' | 'missing'
}

export type MediaKind = 'audio' | 'cleaned' | 'video'

export interface Job {
  id: string
  video: VideoMetadata
  audio_stream_id: string | null
  source_lang: string
  target_lang: string
  transcribe_mode: TranscribeMode
  translate_mode: TranslateMode
  status: JobStatus
  step: JobStep | null
  progress: Progress
  error: JobError | null
  created_at: string
  context_notes: string | null
  isolated: boolean
  edited: boolean
  media: MediaState
  tracks: Track[]
  cues: Cue[]
}

export interface JobSummary {
  id: string
  video_id: string
  title: string
  channel: string | null
  thumbnail: string | null
  duration_ms: number | null
  source_lang: string
  target_lang: string
  translate_mode: TranslateMode
  status: JobStatus
  created_at: string
  edited: boolean
  tracks: Track[]
}

export interface JobPage {
  items: JobSummary[]
  page: number
  page_size: number
  total: number
}

export interface JobListParams {
  status?: string
  lang?: string
  q?: string
  page?: number
  page_size?: number
}

export interface LLMSettingsOut {
  provider: 'openrouter' | 'ollama'
  base_url: string
  has_api_key: boolean
}

export interface TranscriptionSettings {
  model: string
  device: string
  compute_type: string
  word_alignment: boolean
  diarize: boolean
  isolate_vocals: boolean
}

export type ReasoningEffort = 'default' | 'none' | 'minimal' | 'low' | 'medium' | 'high' | 'xhigh'

export interface TranslationSettings {
  model: string
  fix_misheard: boolean
  set_temperature: boolean
  temperature: number
  reasoning_effort: ReasoningEffort
  custom_instructions_on: boolean
  custom_instructions: string
}

export interface DefaultsSettings {
  target_lang: string
  on_existing_captions: 'ask' | 'always_generate' | 'use_existing'
  output_format: OutputFormat
  save_folder: string
}

export type VideoHeight = 360 | 480 | 720 | 1080

export interface MediaSettings {
  download_video: boolean
  max_height: VideoHeight
}

export interface Settings {
  llm: LLMSettingsOut
  transcription: TranscriptionSettings
  translation: TranslationSettings
  media: MediaSettings
  defaults: DefaultsSettings
}

/** PUT body. The api key is write-only, so it replaces has_api_key on the way in. */
export interface SettingsInput extends Omit<Settings, 'llm'> {
  llm: {
    provider: 'openrouter' | 'ollama'
    base_url: string
    api_key?: string | null
  }
}

export interface ConnectionTestResult {
  ok: boolean
  message: string | null
}

export interface ModelInfo {
  id: string
  name: string | null
  /** Reasoning efforts the model accepts; null when the provider does not say. */
  efforts: string[] | null
  effort_required: boolean
  default_effort: string | null
  max_output: number | null
  context_length: number | null
}

export interface Language {
  code: string
  name: string
}

/** SSE payloads from GET /jobs/:id/events. */
export type JobEvent =
  | { type: 'snapshot'; job: Job }
  | { type: 'step'; job_id: string; step: JobStep; status: JobStatus }
  | { type: 'progress'; job_id: string; step: JobStep; done: number; total: number }
  | { type: 'done'; job_id: string }
  | { type: 'canceled'; job_id: string }
  | { type: 'failed'; job_id: string; error: Omit<JobError, 'detail'> }
