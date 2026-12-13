"""
Wire models for jobs, plus converters from the ORM rows.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.video import VideoMetadata

TranscribeMode = Literal["whisper", "existing"]
TranslateMode = Literal["llm", "existing", "none"]
JobStatus = Literal["queued", "running", "done", "failed", "canceled"]
JobStep = Literal["fetch", "isolate", "transcribe", "align", "translate", "build"]


class JobCreate(BaseModel):
    url: str
    audio_stream_id: str | None = None
    source_lang: str = "auto"
    target_lang: str
    transcribe_mode: TranscribeMode = "whisper"
    translate_mode: TranslateMode = "llm"
    # Names, terms or background that help the translation.
    context_notes: str | None = None


class Progress(BaseModel):
    done: int = 0
    total: int = 0
    eta_ms: int | None = None


class JobError(BaseModel):
    code: str
    message: str
    detail: str | None = None
    step: JobStep | None = None


class TrackOut(BaseModel):
    id: str
    label: str
    lang: str
    kind: str
    source: str


class CueOut(BaseModel):
    index: int
    start_ms: int
    end_ms: int
    text: dict[str, str] = Field(default_factory=dict)


class CueEdit(BaseModel):
    track: str
    text: str


class RegenerateIn(BaseModel):
    """Optional changes applied before a job runs again."""

    context_notes: str | None = None


class MediaOut(BaseModel):
    """Which player files are on disk for a job."""

    audio: bool = False
    video: bool = False
    # "none": the result was not made from cleaned audio; "missing": it was,
    # but the file is gone.
    cleaned: Literal["none", "ready", "missing"] = "none"


class JobOut(BaseModel):
    id: str
    video: VideoMetadata
    audio_stream_id: str | None = None
    source_lang: str
    target_lang: str
    transcribe_mode: str
    translate_mode: str
    status: JobStatus
    step: JobStep | None = None
    progress: Progress
    error: JobError | None = None
    created_at: datetime
    context_notes: str | None = None
    isolated: bool = False
    edited: bool = False
    media: MediaOut = Field(default_factory=MediaOut)
    tracks: list[TrackOut] = Field(default_factory=list)
    cues: list[CueOut] = Field(default_factory=list)


class JobSummary(BaseModel):
    """Lightweight shape for the history cards. Carries no cues."""

    id: str
    video_id: str
    title: str
    channel: str | None = None
    thumbnail: str | None = None
    duration_ms: int | None = None
    source_lang: str
    target_lang: str
    translate_mode: str
    status: JobStatus
    created_at: datetime
    edited: bool = False
    tracks: list[TrackOut] = Field(default_factory=list)


class JobPage(BaseModel):
    items: list[JobSummary]
    page: int
    page_size: int
    total: int


def video_of(job) -> VideoMetadata:
    """Rebuild the inspect-shaped video block from the columns copied onto a job."""
    return VideoMetadata(
        video_id=job.video_id,
        url=job.url,
        title=job.title,
        channel=job.channel,
        subscribers=job.subscribers,
        views=job.views,
        uploaded_at=job.uploaded_at,
        duration_ms=job.duration_ms,
        thumbnail=job.thumbnail,
        detected_source_lang=job.detected_source_lang,
        description=job.description,
    )


def error_of(job) -> JobError | None:
    if not job.error_code:
        return None
    return JobError(
        code=job.error_code,
        message=job.error_message or "",
        detail=job.error_detail,
        step=job.error_step,
    )


def tracks_of(job) -> list[TrackOut]:
    return [
        TrackOut(id=t.track_id, label=t.label, lang=t.lang, kind=t.kind, source=t.source)
        for t in job.tracks
    ]


def to_job_out(job) -> JobOut:
    """Full job including cues."""
    # Imported here: the media service imports this module for MediaOut.
    from app.services.media import media_state

    return JobOut(
        id=job.id,
        video=video_of(job),
        audio_stream_id=job.audio_stream_id,
        source_lang=job.source_lang,
        target_lang=job.target_lang,
        transcribe_mode=job.transcribe_mode,
        translate_mode=job.translate_mode,
        status=job.status,
        step=job.step,
        progress=Progress(done=job.progress_done, total=job.progress_total, eta_ms=job.eta_ms),
        error=error_of(job),
        created_at=job.created_at,
        context_notes=job.context_notes,
        isolated=bool(job.isolated),
        edited=bool(job.edited),
        media=media_state(job),
        tracks=tracks_of(job),
        cues=[
            CueOut(index=c.index, start_ms=c.start_ms, end_ms=c.end_ms, text=c.text or {})
            for c in job.cues
        ],
    )


def to_job_summary(job) -> JobSummary:
    """History card shape, without cues."""
    return JobSummary(
        id=job.id,
        video_id=job.video_id,
        title=job.title,
        channel=job.channel,
        thumbnail=job.thumbnail,
        duration_ms=job.duration_ms,
        source_lang=job.source_lang,
        target_lang=job.target_lang,
        translate_mode=job.translate_mode,
        status=job.status,
        created_at=job.created_at,
        edited=bool(job.edited),
        tracks=tracks_of(job),
    )
