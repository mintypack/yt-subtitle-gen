"""
Wire models for the settings document.

The API key is write-only: it is accepted on PUT and never sent back on GET.
"""

from typing import Literal

from pydantic import BaseModel, Field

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
    verify_with_api: bool = False
    verify_model: str = "google/gemini-3.5-flash-lite"


class TranslationSettings(BaseModel):
    model: str = "google/gemini-3.5-flash-lite"
    temperature: float = 0.3
    batch_size: int = 40
    review_pass: bool = False
    review_model: str = "google/gemini-3.5-flash-lite"


class DefaultsSettings(BaseModel):
    target_lang: str = "en"
    on_existing_captions: Literal["ask", "always_generate", "use_existing"] = "ask"
    output_format: Literal["srt", "vtt", "txt"] = "srt"
    save_folder: str = "~/Downloads/subgen"


class SettingsIn(BaseModel):
    llm: LLMSettingsIn = Field(default_factory=LLMSettingsIn)
    transcription: TranscriptionSettings = Field(default_factory=TranscriptionSettings)
    translation: TranslationSettings = Field(default_factory=TranslationSettings)
    defaults: DefaultsSettings = Field(default_factory=DefaultsSettings)


class SettingsOut(BaseModel):
    llm: LLMSettingsOut = Field(default_factory=LLMSettingsOut)
    transcription: TranscriptionSettings = Field(default_factory=TranscriptionSettings)
    translation: TranslationSettings = Field(default_factory=TranslationSettings)
    defaults: DefaultsSettings = Field(default_factory=DefaultsSettings)


class ConnectionTestResult(BaseModel):
    ok: bool
    message: str | None = None


class ModelInfo(BaseModel):
    id: str
    name: str | None = None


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
        defaults=stored.defaults,
    )
