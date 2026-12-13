"""
Wire models for the settings document.

The API key is write-only: it is accepted on PUT and never sent back on GET.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Provider = Literal["openrouter", "ollama"]


class LLMSettingsIn(BaseModel):
    provider: Provider = "openrouter"
    base_url: str = "https://openrouter.ai/api/v1"
    api_key: str | None = None


class LLMSettingsOut(BaseModel):
    provider: Provider = "openrouter"
    base_url: str = "https://openrouter.ai/api/v1"
    has_api_key: bool = False


class TranscriptionSettings(BaseModel):
    model: str = "large-v3"
    device: str = "cuda"
    compute_type: str = "float16"
    word_alignment: bool = True
    diarize: bool = False
    isolate_vocals: bool = False


ReasoningEffort = Literal["default", "none", "minimal", "low", "medium", "high", "xhigh"]


class TranslationSettings(BaseModel):
    model: str = "google/gemini-3.5-flash-lite"
    # Ask the model to correct misheard words in a Whisper transcript too.
    fix_misheard: bool = False
    # Off leaves temperature out of the request, so the provider default applies.
    set_temperature: bool = False
    temperature: float = 0.3
    # "default" sends no reasoning setting.
    reasoning_effort: ReasoningEffort = "default"
    # On replaces the built-in style instructions; the app's own rules still apply.
    custom_instructions_on: bool = False
    custom_instructions: str = ""

    @model_validator(mode="after")
    def _instructions_present(self) -> "TranslationSettings":
        if self.custom_instructions_on and not self.custom_instructions.strip():
            raise ValueError("Custom translation instructions are on but empty.")
        return self


class MediaSettings(BaseModel):
    # Fetch a muted video for the review player after each job and on Fetch media.
    download_video: bool = False
    max_height: Literal[360, 480, 720, 1080] = 720


class DefaultsSettings(BaseModel):
    target_lang: str = "en"
    on_existing_captions: Literal["ask", "always_generate", "use_existing"] = "ask"
    output_format: Literal["srt", "vtt", "txt"] = "srt"
    save_folder: str = "~/Downloads/subgen"


class SettingsIn(BaseModel):
    llm: LLMSettingsIn = Field(default_factory=LLMSettingsIn)
    transcription: TranscriptionSettings = Field(default_factory=TranscriptionSettings)
    translation: TranslationSettings = Field(default_factory=TranslationSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    defaults: DefaultsSettings = Field(default_factory=DefaultsSettings)


class SettingsOut(BaseModel):
    llm: LLMSettingsOut = Field(default_factory=LLMSettingsOut)
    transcription: TranscriptionSettings = Field(default_factory=TranscriptionSettings)
    translation: TranslationSettings = Field(default_factory=TranslationSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    defaults: DefaultsSettings = Field(default_factory=DefaultsSettings)


class ConnectionTestResult(BaseModel):
    ok: bool
    message: str | None = None


class ModelInfo(BaseModel):
    id: str
    name: str | None = None
    # Reasoning efforts the model accepts; None when the provider does not say.
    efforts: list[str] | None = None
    # The model always reasons, so an effort of "none" is rejected.
    effort_required: bool = False
    # The effort the model uses when none is sent.
    default_effort: str | None = None
    # Most output tokens one reply may have, reasoning included.
    max_output: int | None = None
    context_length: int | None = None


def to_settings_out(stored: SettingsIn) -> SettingsOut:
    """Drop the api key and replace it with a presence flag."""
    return SettingsOut(
        llm=LLMSettingsOut(
            provider=stored.llm.provider,
            base_url=stored.llm.base_url,
            has_api_key=bool(stored.llm.api_key),
        ),
        transcription=stored.transcription,
        translation=stored.translation,
        media=stored.media,
        defaults=stored.defaults,
    )
