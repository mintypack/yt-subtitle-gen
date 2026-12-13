from datetime import date, datetime

from pydantic import BaseModel, Field


class InspectRequest(BaseModel):
    url: str


class AudioStream(BaseModel):
    id: str
    lang: str
    original: bool


class CaptionTrack(BaseModel):
    lang: str
    kind: str  # "manual" or "auto"


class CachedJob(BaseModel):
    job_id: str
    created_at: datetime
    target_lang: str
    status: str
    edited: bool = False


class VideoMetadata(BaseModel):
    video_id: str
    url: str
    title: str
    channel: str | None = None
    subscribers: int | None = None
    views: int | None = None
    uploaded_at: date | None = None
    # Live streams and some extractions report no duration.
    duration_ms: int | None = None
    thumbnail: str | None = None
    detected_source_lang: str | None = None
    description: str | None = None
    audio_streams: list[AudioStream] = Field(default_factory=list)
    caption_tracks: list[CaptionTrack] = Field(default_factory=list)
    # null when the video has not been processed before
    cached_job: CachedJob | None = None
