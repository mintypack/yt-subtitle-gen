"""
Player media for a job: which files are kept, fetching them, and finding them.
"""

from pathlib import Path
from typing import Literal

from app.config import settings
from app.schemas.job import MediaOut
from app.schemas.settings import SettingsIn
from app.services import separate, youtube

MediaKind = Literal["audio", "cleaned", "video"]


def media_state(job) -> MediaOut:
    """Report which of the job's player files are on disk."""
    if job.isolated:
        cleaned = "ready" if file_for(job, "cleaned") else "missing"
    else:
        cleaned = "none"
    return MediaOut(
        audio=file_for(job, "audio") is not None,
        video=file_for(job, "video") is not None,
        cleaned=cleaned,
    )


def file_for(job, kind: MediaKind) -> Path | None:
    """The kept file of one kind for a job, or None when there is none."""
    if kind == "video":
        return youtube.video_cache_path(settings.video_dir, job.video_id)
    if kind == "audio":
        path = youtube.audio_cache_path(settings.audio_dir, job.video_id, job.audio_stream_id)
    else:
        path = separate.cleaned_cache_path(settings.audio_dir, job.video_id, job.audio_stream_id)
    return path if path.exists() and path.stat().st_size > 0 else None


def fetch_media(job, cfg: SettingsIn) -> MediaOut:
    """Download the job's audio, and its video when the setting asks for one.

    Uses yt-dlp only, so it works for any job, including ones whose subtitles
    came from published captions. Cleaned audio is never made here: that needs
    the GPU and happens in a generation run.

    Raises:
        InvalidURLError, DownloadFailedError, VideoUnavailableError: As
            youtube.download_audio and youtube.download_video raise them.
    """
    youtube.download_audio(job.url, settings.audio_dir, job.audio_stream_id)
    if cfg.media.download_video:
        youtube.download_video(job.url, settings.video_dir, cfg.media.max_height)
    return media_state(job)
